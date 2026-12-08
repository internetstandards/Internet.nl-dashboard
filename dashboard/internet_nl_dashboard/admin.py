# SPDX-License-Identifier: Apache-2.0
import logging
import re
from datetime import datetime, timedelta, timezone

import nested_admin
from actstream.models import Action as ActstreamAction
from celery import group
from constance import config
from constance.admin import Config, ConstanceAdmin, ConstanceForm
from django.contrib import admin, messages
from django.contrib.admin import SimpleListFilter
from django.contrib.admin.views.main import ChangeList
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.contrib.humanize.templatetags.humanize import naturaltime
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max, Q, Subquery
from django.http import Http404, HttpResponseRedirect
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django_celery_beat.admin import PeriodicTaskAdmin, PeriodicTaskForm
from django_celery_beat.models import CrontabSchedule, PeriodicTask
from import_export import resources
from import_export.admin import ImportExportModelAdmin
from jet.admin import CompactInline
from websecmap.scanners_internet_nl_web.admin import InternetNLV2ScanAdmin
from websecmap.scanners_internet_nl_web.models import InternetNLV2Scan, InternetNLV2StateLog

from dashboard.internet_nl_dashboard import models
from dashboard.internet_nl_dashboard.forms import CustomAccountModelForm
from dashboard.internet_nl_dashboard.logic.domains import scan_urllist_now_ignoring_business_rules
from dashboard.internet_nl_dashboard.logic.mail import send_scan_finished_mails
from dashboard.internet_nl_dashboard.models import (
    Account,
    AccountInternetNLScan,
    AccountInternetNLScanLog,
    DashboardUser,
    TaggedUrlInUrllist,
    UploadLog,
    UrlList,
)
from dashboard.internet_nl_dashboard.scanners.scan_internet_nl_per_account import (
    creating_report,
    progress_running_scan,
    recover_and_retry,
)

log = logging.getLogger(__package__)
MAX_ACTIVITY_FILTER_OPTIONS = 400


class InputListFilter(admin.FieldListFilter):
    """Filter by a related object's ID or text without loading every possible choice."""

    template = "admin/input_filter.html"

    def __init__(self, field, request, params, model, model_admin, field_path):
        self.input_type = "number" if field.is_relation else "text"
        lookup = f"{field.target_field.name}__exact" if field.is_relation else "icontains"
        self.parameter_name = f"{field_path}__{lookup}"
        super().__init__(field, request, params, model, model_admin, field_path)
        if field.is_relation:
            self.title = f"{self.title} ID"
        if self.parameter_name in self.used_parameters:
            values = self.used_parameters[self.parameter_name]
            self.used_parameters[self.parameter_name] = [value for value in values if value.strip()]
            if not self.used_parameters[self.parameter_name]:
                del self.used_parameters[self.parameter_name]

    def expected_parameters(self):
        return [self.parameter_name]

    def choices(self, changelist):
        yield {
            "value": self.used_parameters.get(self.parameter_name, [""])[-1],
            "other_parameters": (
                (name, value)
                for name, values in changelist.filter_params.items()
                if name != self.parameter_name
                for value in values
            ),
            "clear_url": changelist.get_query_string(remove=[self.parameter_name]),
        }


def only_alphanumeric(data: str) -> str:
    return re.sub(r"[^A-Za-z0-9 ]+", "", data)


class MyPeriodicTaskForm(PeriodicTaskForm):

    fieldsets = PeriodicTaskAdmin.fieldsets

    """
    Interval schedule does not support due_ or something. Which is absolutely terrible and vague.
    I can't understand why there is not an is_due() for each type of schedule. This makes it very hazy
    when something will run.

    Because of this, we'll move to the horrifically designed absolute nightmare format Crontab.
    Crontab would be half-great if the parameters where named.

    Get your crontab guru going, this is the only way you'll understand what you're doing.
    https://crontab.guru/#0_21_*_*_*
    """

    def clean(self):
        print("cleaning")
        cleaned_data = super().clean()

        # if not self.cleaned_data['last_run_at']:
        #     self.cleaned_data['last_run_at'] = datetime.now(timezone.utc)

        return cleaned_data


class IEPeriodicTaskAdmin(PeriodicTaskAdmin, ImportExportModelAdmin):
    # most / all time schedule functions in celery beat are moot. So the code below likely makes no sense.

    list_display = (
        "name_safe",
        "enabled",
        "interval",
        "crontab",
        "next",
        "due",
        "precise",
        "last_run_at",
        "queue",
        "task",
        "args",
        "last_run",
        "runs",
    )

    list_filter = ("enabled", "queue", "crontab")

    search_fields = ("name", "queue", "args")

    form = MyPeriodicTaskForm

    save_as = True

    @staticmethod
    def name_safe(obj):
        return mark_safe(only_alphanumeric(obj.name))  # nosec

    @staticmethod
    def last_run(obj):
        return obj.last_run_at

    @staticmethod
    def runs(obj):
        # print(dir(obj))
        return obj.total_run_count

    @staticmethod
    def due(obj):
        if obj.last_run_at:
            return obj.schedule.remaining_estimate(last_run_at=obj.last_run_at)

        # y in seconds
        _, y_in_seconds = obj.schedule.is_due(last_run_at=datetime.now(timezone.utc))
        date = datetime.now(timezone.utc) + timedelta(seconds=y_in_seconds)

        return naturaltime(date)

    @staticmethod
    def precise(obj):
        if obj.last_run_at:
            return obj.schedule.remaining_estimate(last_run_at=obj.last_run_at)

        return obj.schedule.remaining_estimate(last_run_at=datetime.now(timezone.utc))

    @staticmethod
    def next(obj):
        if obj.last_run_at:
            return obj.schedule.remaining_estimate(last_run_at=obj.last_run_at)

        # y in seconds
        _, y_in_seconds = obj.schedule.is_due(last_run_at=datetime.now(timezone.utc))
        # somehow the cron jobs still give the correct countdown even last_run_at is not set.

        date = datetime.now(timezone.utc) + timedelta(seconds=y_in_seconds)

        return date

    class Meta:  # pylint: disable=too-few-public-methods
        ordering = ["-name"]


class IECrontabSchedule(ImportExportModelAdmin):
    pass


admin.site.unregister(PeriodicTask)
admin.site.unregister(CrontabSchedule)
admin.site.register(PeriodicTask, IEPeriodicTaskAdmin)
admin.site.register(CrontabSchedule, IECrontabSchedule)


class DashboardUserInline(CompactInline):
    model = DashboardUser
    can_delete = False
    verbose_name_plural = "Dashboard Users"


# Thank you:
# https://stackoverflow.com/questions/47941038/how-should-i-add-django-import-export-on-the-user-model?rq=1
class UserResource(resources.ModelResource):
    class Meta:  # pylint: disable=too-few-public-methods
        model = User
        # fields = ('first_name', 'last_name', 'email')


class GroupResource(resources.ModelResource):
    class Meta:  # pylint: disable=too-few-public-methods
        model = Group


class UserAdmin(BaseUserAdmin, ImportExportModelAdmin):
    resource_class = UserResource
    inlines = (DashboardUserInline,)

    list_display = (
        "username",
        "in_account",
        "first_name",
        "last_name",
        "email",
        "is_active",
        "is_staff",
        "is_superuser",
        "last_login",
    )

    list_filter = ["is_active", "is_staff", "is_superuser"][::-1]

    search_fields = [
        "username",
        "dashboarduser__account__name",
        "dashboarduser__account__internet_nl_api_username",
    ]

    @staticmethod
    def in_account(obj):
        user = DashboardUser.objects.all().filter(user=obj).first()

        if not user:
            return "-"

        return user.account


# I don't know if the permissions between two systems have the same numbers... Only one way to find out :)
class GroupAdmin(BaseGroupAdmin, ImportExportModelAdmin):
    resource_class = GroupResource


admin.site.unregister(User)
admin.site.register(User, UserAdmin)
admin.site.unregister(Group)
admin.site.register(Group, GroupAdmin)


def _generic_action_relation_lookups(queryset, relation_name: str):
    content_type_field = f"{relation_name}_content_type_id"
    object_id_field = f"{relation_name}_object_id"

    pairs = list(
        queryset.exclude(**{content_type_field: None})
        .exclude(**{object_id_field: None})
        .values_list(content_type_field, object_id_field)
        .distinct()
        .order_by(content_type_field, object_id_field)[:MAX_ACTIVITY_FILTER_OPTIONS]
    )
    content_types = ContentType.objects.in_bulk({content_type_id for content_type_id, _ in pairs})

    lookups = []
    for content_type_id, object_id in pairs:
        content_type = content_types.get(content_type_id)
        if not content_type:
            continue

        label = f"{content_type.app_label}.{content_type.model}:{object_id}"
        model_class = content_type.model_class()
        if model_class:
            try:
                obj = model_class._default_manager.filter(pk=object_id).first()
                if obj is not None:
                    label = f"{content_type.app_label}.{content_type.model}: {obj}"
            except BaseException:  # pylint: disable=broad-except
                pass

        lookups.append((f"{content_type_id}:{object_id}", label))

    return lookups


class ActorListFilter(SimpleListFilter):
    title = "actor"
    parameter_name = "actor"

    def lookups(self, request, model_admin):
        return _generic_action_relation_lookups(model_admin.get_queryset(request), "actor")

    def queryset(self, request, queryset):
        if not self.value():
            return queryset

        if ":" not in self.value():
            return queryset
        content_type_id, object_id = self.value().split(":", 1)
        return queryset.filter(actor_content_type_id=content_type_id, actor_object_id=object_id)


class TargetListFilter(SimpleListFilter):
    title = "target"
    parameter_name = "target"

    def lookups(self, request, model_admin):
        return _generic_action_relation_lookups(model_admin.get_queryset(request), "target")

    def queryset(self, request, queryset):
        if not self.value():
            return queryset

        if ":" not in self.value():
            return queryset
        content_type_id, object_id = self.value().split(":", 1)
        return queryset.filter(target_content_type_id=content_type_id, target_object_id=object_id)


class ActionInspectionAdmin(admin.ModelAdmin):
    date_hierarchy = "timestamp"
    list_display = ("__str__", "actor", "verb", "target", "public")
    list_editable = ("verb",)
    list_filter = (ActorListFilter, "verb", TargetListFilter, "public", "timestamp")
    raw_id_fields = ("actor_content_type", "target_content_type", "action_object_content_type")
    search_fields = ("verb", "description", "actor_object_id", "target_object_id", "action_object_object_id")


# Overwrite the ugly Constance forms with something nicer
class CustomConfigForm(ConstanceForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # ... do stuff to make your settings form nice ...


class ConfigAdmin(ConstanceAdmin):
    change_list_form = CustomConfigForm
    change_list_template = "admin/config/settings.html"


admin.site.unregister([Config])
admin.site.register([Config], ConfigAdmin)


@admin.register(Account)
class AccountAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    form = CustomAccountModelForm

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(user_count=Count("dashboarduser"))

    list_display = (
        "name",
        "internet_nl_api_username",
        "can_connect_to_internet_nl_api",
        "no_of_users",
    )
    search_fields = ("name", "can_connect_to_internet_nl_api")
    # list_filter = [][::-1]
    fields = ("name", "report_settings", "internet_nl_api_username", "new_password")

    # cannot use the DashboardUserInline, it acts like there are three un-assigned users and it breaks the 1 to 1
    # relation with the DashboardUser to user. Perhaps because Jet doesn't understands that type of relationship
    # in an inline, or this inline is just not designed for it.
    # inlines = [DashboardUserInline]

    # It's also impossible to 'just show a list of scans' through the many to many relationship. While we can
    # show the relationship with no effort, the contents or a list view of these scans remains invisible.
    # Even with .though models and declaring an N-N relationship explicitly in the Account model, it remains impossible
    # to get a nice list view. We can achieve it by using nested_admin, but that increases complexity a lot.
    # inlines = [CurrentScanInline]

    @staticmethod
    def no_of_users(obj):
        return mark_safe(
            f"<a href='/admin/auth/user/?q={only_alphanumeric(obj.name)}#/tab/inline_0/'>"  # nosec
            f"🔎 {obj.user_count}"
        )

    def save_model(self, request, obj, form, change):

        # If the internet_nl_api_password changed, encrypt the new value.
        # Example usage and docs: https://github.com/pyca/cryptography
        if "new_password" in form.changed_data:
            obj.internet_nl_api_password = Account.encrypt_password(form.cleaned_data.get("new_password"))

        # check if the username / password combination is valid

        super().save_model(request, obj, form, change)

    actions = []

    def check_api_connectivity(self, request, queryset):
        for account in queryset:
            username = account.internet_nl_api_username
            password = account.decrypt_password()
            account.can_connect_to_internet_nl_api = account.connect_to_internet_nl_api(username, password)
            account.save()
        self.message_user(request, "Checked account API connectivity.")

    # suppressing error: "Callable[[Any, Any, Any], Any]" has no attribute "short_description"
    # This comes from the manual... so, well.
    check_api_connectivity.short_description = "Check API credentials"  # type: ignore
    actions.append("check_api_connectivity")


class UrlListChangeList(ChangeList):
    def get_results(self, request):
        super().get_results(request)
        # Batch statistics for the current page, after filtering, counting and pagination.
        self.result_list = list(self.result_list)
        if not self.result_list:
            return
        visible_ids = tuple(urllist.id for urllist in self.result_list)
        live_url = Q(url__is_dead=False, url__not_resolvable=False)
        statistics = {
            row["urllist"]: row
            for row in TaggedUrlInUrllist.objects.filter(urllist__in=visible_ids)
            .order_by()
            .values("urllist")
            .annotate(
                url_count=Count("url", filter=live_url, distinct=True),
                endpoint_count=Count("url__endpoint", filter=live_url & Q(url__endpoint__is_dead=False), distinct=True),
            )
        }
        latest_scans = (
            AccountInternetNLScan.objects.filter(urllist__in=visible_ids)
            .order_by()
            .values("urllist")
            .annotate(latest=Max("id"))
            .values("latest")
        )
        states = dict(
            AccountInternetNLScan.objects.filter(id__in=Subquery(latest_scans)).values_list("urllist", "state")
        )
        for urllist in self.result_list:
            totals = statistics.get(urllist.id, {})
            urllist.url_count = totals.get("url_count", 0)
            urllist.endpoint_count = totals.get("endpoint_count", 0)
            urllist.last_scan_state = None if urllist.is_deleted else states.get(urllist.id)


@admin.register(UrlList)
class UrlListAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    list_select_related = ("account",)

    def get_changelist(self, request, **kwargs):
        return UrlListChangeList

    list_display = (
        "id",
        "name",
        "account",
        "scan_type",
        "no_of_urls",
        "no_of_endpoints",
        "automated_scan_frequency",
        "last_manual_scan",
        "is_deleted",
        "is_scan_now_available",
    )
    search_fields = ("name", "account__name")
    list_filter = [
        "account",
        "is_deleted",
        "scan_type",
        "enable_scans",
        "automated_scan_frequency",
        "last_manual_scan",
    ][::-1]

    # we don't add the urls as that might cause a deletion by mistake
    fields = (
        "name",
        "account",
        "scan_type",
        "enable_scans",
        "automated_scan_frequency",
        "scheduled_next_scan",
        "last_manual_scan",
        "is_deleted",
        "deleted_on",
        "enable_report_sharing_page",
        "automatically_share_new_reports",
        "default_public_share_code_for_new_reports",
    )

    @staticmethod
    def no_of_urls(obj):
        return obj.url_count

    @staticmethod
    def no_of_endpoints(obj):
        return obj.endpoint_count

    @staticmethod
    @admin.display(boolean=True)
    def is_scan_now_available(obj):
        return obj.enable_scans and (obj.last_scan_state is None or obj.last_scan_state in ("finished", "cancelled"))

    actions = []

    def scan_urllist_now(self, request, queryset):
        feedback = ""
        for urllist in queryset:
            feedback += repr(f"List #{urllist.id}: {scan_urllist_now_ignoring_business_rules(urllist)} ")

        self.message_user(request, feedback)

    # suppressing error: "Callable[[Any, Any, Any], Any]" has no attribute "short_description"
    # This comes from the manual... so, well.
    scan_urllist_now.short_description = "Scan now (bypassing quota and business rules)"  # type: ignore
    actions.append("scan_urllist_now")


@admin.register(TaggedUrlInUrllist)
class TaggedUrlInUrllistAdmin(ImportExportModelAdmin, admin.ModelAdmin):

    list_display = ("url", "urllist")
    fields = ("url", "urllist", "tags")
    raw_id_fields = ("url", "urllist")


class InternetNLV2StateLogInline(nested_admin.NestedTabularInline):  # pylint: disable=no-member too-few-public-methods
    model = InternetNLV2StateLog
    can_delete = False

    readonly_fields = ("state", "state_message", "last_state_check", "at_when")

    def has_add_permission(self, *args, **kwargs):
        return False


class AccountInternetNLScanLogInl(nested_admin.NestedTabularInline):  # pylint: disable=no-member too-few-public-methods
    model = AccountInternetNLScanLog
    can_delete = False
    # readonly_fields = ('scan', 'account', 'urllist', 'log')
    readonly_fields = ("state", "at_when")
    # todo: restrict any form of editing and creating things here.

    def has_add_permission(self, *args, **kwargs):
        return False


class AccountInternetNLScanInline(nested_admin.NestedTabularInline):  # pylint: disable=no-member too-few-public-methods
    model = AccountInternetNLScan
    can_delete = False
    inlines = [AccountInternetNLScanLogInl]

    readonly_fields = (
        "account",
        "urllist",
        "report",
        "state",
        "started_on",
        "finished_on",
        "state_changed_on",
    )

    def has_add_permission(self, *args, **kwargs):
        return False


class DashboardScanActionsMixin:
    actions = [
        "attempt_rollback",
        "progress_scan",
        "send_finish_mail",
        "create_extra_report",
        "reset",
    ]

    @staticmethod
    def get_dashboard_scan_queryset(queryset):
        return queryset

    @admin.action(description="Reset / Re-Request")
    def reset(self, request, queryset):
        queued = 0
        for scan in self.get_dashboard_scan_queryset(queryset):
            scan.state = "requested"
            scan.save()
            queued += 1
        self.message_user(request, f"Reset {queued} dashboard scan(s) directly (state may be overwritten via async).")

    @admin.action(description="Attempt rollback (async)")
    def attempt_rollback(self, request, queryset):
        queued = 0
        for scan in self.get_dashboard_scan_queryset(queryset):
            recover_and_retry.apply_async([scan.id])
            queued += 1
        self.message_user(request, f"Rolling back {queued} dashboard scan(s) asynchronously.")

    @admin.action(description="Progress scan (async)")
    def progress_scan(self, request, queryset):
        queued = 0
        for scan in self.get_dashboard_scan_queryset(queryset):
            tasks = progress_running_scan(scan.id)
            tasks.apply_async()
            queued += 1
        self.message_user(request, f"Attempting to progress {queued} dashboard scan(s) asynchronously.")

    @admin.action(description="Queue finished mail (finished only)")
    def send_finish_mail(self, request, queryset):
        sent = 0
        skipped = 0
        for scan in self.get_dashboard_scan_queryset(queryset):
            if scan.finished:
                send_scan_finished_mails(scan.id)
                sent += 1
            else:
                skipped += 1
        self.message_user(request, f"Queued {sent} finished mail task(s); skipped {skipped} unfinished scan(s).")

    @admin.action(description="Create additional report (async) (finished only)")
    def create_extra_report(self, request, queryset):
        tasks = [creating_report(scan.id) for scan in self.get_dashboard_scan_queryset(queryset)]
        if not tasks:
            self.message_user(request, "No related dashboard scans found.", level=messages.WARNING)
            return
        group(tasks).apply_async()
        self.message_user(request, f"Creating additional reports for {len(tasks)} dashboard scan(s) asynchronously.")


@admin.register(AccountInternetNLScan)
class AccountInternetNLScanAdmin(DashboardScanActionsMixin, ImportExportModelAdmin, admin.ModelAdmin):

    class Media:
        css = {"all": ("css/account_scan_admin.css",)}

    def get_queryset(self, request):
        qs = super().get_queryset(request)

        # prefetch account, scan and urllist, as loading this takes ages because of subqueries.
        qs = qs.select_related("account", "urllist__account", "scan", "report")

        # this column prevents loading of long lists
        qs = qs.defer(
            "scan__subject_urls",
            "scan__retrieved_scan_report",
            "scan__retrieved_scan_report_technical",
            "report__calculation",
        )

        return qs

    inlines = [AccountInternetNLScanLogInl]

    list_display = (
        "id",
        "rollback_button",
        "progress_button",
        "account",
        "account__name",
        "state",
        "internetnl_scan",
        "internetnl_scan_type",
        "urllist",
        "started_on",
        "finished_on",
        "report",
    )

    list_filter = ["account", ("urllist", InputListFilter), "state", "started_on", "finished_on"][::-1]
    search_fields = ("urllist__name", "account__name")

    fields = (
        "state",
        "state_changed_on",
        "account",
        "scan",
        "urllist",
        "started_on",
        "finished_on",
    )

    readonly_fields = ("account", "scan", "urllist")

    def get_list_display(self, request):
        columns = super().get_list_display(request)
        if self.has_change_permission(request):
            return columns
        return tuple(column for column in columns if column not in ("rollback_button", "progress_button"))

    def changelist_view(self, request, extra_context=None):
        if request.method != "POST" or (row_action := request.POST.get("_scan_row_action")) is None:
            return super().changelist_view(request, extra_context)

        action_name, _, scan_id = row_action.partition(":")
        actions = {"attempt_rollback": self.attempt_rollback, "progress_scan": self.progress_scan}
        action = actions.get(action_name)
        if action is None or not self.has_change_permission(request):
            raise PermissionDenied

        scan = self.get_object(request, scan_id)
        if scan is None:
            raise Http404("Dashboard scan not found.")
        if not self.has_change_permission(request, scan):
            raise PermissionDenied

        action(request, self.get_queryset(request).filter(id=scan.id))
        return HttpResponseRedirect(request.get_full_path())

    @staticmethod
    @admin.display(description="Rollback")
    def rollback_button(obj):
        return format_html(
            '<button type="submit" class="button scan-row-action" name="_scan_row_action" '
            'value="attempt_rollback:{}">Rollback</button>',
            obj.id,
        )

    @staticmethod
    @admin.display(description="Progress")
    def progress_button(obj):
        return format_html(
            '<button type="submit" class="button scan-row-action" name="_scan_row_action" '
            'value="progress_scan:{}">Progress</button>',
            obj.id,
        )

    @staticmethod
    def account__name(obj):
        return obj.account.internet_nl_api_username

    @staticmethod
    def internetnl_scan(obj):
        return obj.scan.id if obj.scan else None

    @staticmethod
    def internetnl_scan_type(obj):
        return obj.scan.type if obj.scan else None


class InternetNLV2ScanAdminNew(
    DashboardScanActionsMixin, InternetNLV2ScanAdmin, nested_admin.NestedModelAdmin
):  # pylint: disable=no-member
    # add some inlines to make debugging easier.
    def get_queryset(self, request):
        qs = super().get_queryset(request)

        # this column prevents loading of long lists
        qs = qs.defer("subject_urls", "retrieved_scan_report", "retrieved_scan_report_technical")

        return qs

    list_display = (
        "id",
        "type",
        "scan_id",
        "online",
        "state",
        "state_message",
        "last_state_check",
        "last_state_change",
        "account_scan",
    )

    list_filter = InternetNLV2ScanAdmin.list_filter + ()

    @staticmethod
    def get_dashboard_scan_queryset(queryset):
        return AccountInternetNLScan.objects.filter(scan_id__in=queryset.values_list("pk", flat=True)).select_related(
            "account", "scan", "urllist"
        )

    @staticmethod
    @admin.display(description="Online")
    def online(obj):
        if not obj.scan_id:
            return None
        url = f"{str(config.INTERNET_NL_API_URL).rstrip("/")}/requests/{obj.scan_id}"
        return format_html('<a href="{}" target="_blank" rel="noopener noreferrer">online</a>', url)

    def account_scan(self, obj):
        account = (
            AccountInternetNLScan.objects.all()
            .filter(scan=obj)
            .only("id", "account__internet_nl_api_username", "urllist__name")
            .first()
        )
        return (
            f"{account.id} - {account.account.internet_nl_api_username} - " f"{account.urllist.name}"
            if account
            else None
        )

    inlines = [InternetNLV2StateLogInline, AccountInternetNLScanInline]


def create_modeladmin(modeladmin, model, name=None):
    # This creates a proxy model so there can be a different view on organization data.
    # In this case we can create WhoisOrganization which only allows easy overview and record editing
    # of registrar information.
    # https://stackoverflow.com/questions/2223375/multiple-modeladmins-views-for-same-model-in-django-admin
    class Meta:  # pylint: disable=too-few-public-methods
        proxy = True
        app_label = model._meta.app_label

    attrs = {"__module__": "", "Meta": Meta}

    newmodel = type(name, (model,), attrs)

    admin.site.register(newmodel, modeladmin)
    return modeladmin


create_modeladmin(InternetNLV2ScanAdminNew, name="internetNlScanInspection", model=InternetNLV2Scan)
create_modeladmin(ActionInspectionAdmin, name="actionInspection", model=ActstreamAction)


@admin.register(AccountInternetNLScanLog)
class AccountInternetNLScanLogAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    show_full_result_count = False
    raw_id_fields = ("scan",)

    @admin.display(ordering="scan__id", description="Scan id")
    def scan_pk(self, obj):
        return obj.scan.id

    @admin.display(ordering="scan__urllist__name", description="URL list")
    def scan_urllist_name(self, obj):
        return obj.scan.urllist.name

    @admin.display(ordering="scan__account__name", description="Account")
    def scan_account_name(self, obj):
        return obj.scan.account.name

    # prevent fetching report files: See sentry issue 7037647108
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related("scan", "scan__urllist", "scan__account").only(
            "id",
            "state",
            "at_when",
            "scan",
            "scan__id",
            "scan__urllist__name",
            "scan__account__name",
        )

    list_display = (
        "id",
        "scan_pk",
        "scan_urllist_name",
        "scan_account_name",
        "state",
        "at_when",
    )
    list_filter = [("scan", InputListFilter), "state", "at_when", "scan__account"][::-1]
    search_fields = ("scan__urllist__name", "scan__account__name")
    readonly_fields = ("id", "scan_pk", "scan_urllist_name", "scan_account_name")
    fields = (
        "id",
        "scan",
        "scan_pk",
        "scan_urllist_name",
        "scan_account_name",
        "state",
        "at_when",
    )


@admin.register(UploadLog)
class UploadLogAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    list_select_related = ("user__account", "user__user")
    raw_id_fields = ("user",)
    list_display = (
        "original_filename",
        "internal_filename",
        "status",
        "message",
        "user",
        "upload_date",
        "filesize",
    )
    search_fields = ("internal_filename", "orginal_filename", "status")
    list_filter = [("message", InputListFilter), "upload_date", ("user", InputListFilter)][::-1]

    fields = (
        "original_filename",
        "internal_filename",
        "status",
        "message",
        "user",
        "upload_date",
        "filesize",
    )


@admin.register(models.SubdomainDiscoveryScan)
class SubdomainDiscoveryScanAdmin(ImportExportModelAdmin, admin.ModelAdmin):
    raw_id_fields = ("urllist",)
    list_display = ("urllist", "state", "state_changed_on", "state_message")
    fields = (
        "urllist",
        "state",
        "state_changed_on",
        "state_message",
        "domains_discovered",
    )
    list_filter = ("state", "state_changed_on", ("state_message", InputListFilter))


@admin.register(models.UrlListReport)
class UrlListReportAdmin(ImportExportModelAdmin, admin.ModelAdmin):

    @staticmethod
    def inspect_list(obj):
        return format_html(
            '<a href="../../internet_nl_dashboard/urllist/{id}/change">inspect</a>',
            id=format(obj.id),
        )

    # do NOT load the calculation field, as that will be slow.
    # https://stackoverflow.com/questions/34774028/how-to-ignore-loading-huge-fields-in-django-admin-list-display
    def get_queryset(self, request):
        qs = super().get_queryset(request)

        # tell Django to not retrieve mpoly field from DB
        qs = qs.select_related("urllist__account").defer("calculation")
        return qs

    list_display = (
        "urllist",
        "average_internet_nl_score",
        "high",
        "medium",
        "low",
        "ok",
        "total_endpoints",
        "ok_endpoints",
        "is_publicly_shared",
        "is_shared_on_homepage",
        "at_when",
        "inspect_list",
    )
    search_fields = ["at_when"]
    list_filter = [("urllist", InputListFilter), "at_when", "is_publicly_shared"][::-1]
    raw_id_fields = ("urllist",)
    fields = (
        "urllist",
        "report_type",
        "is_publicly_shared",
        "is_shared_on_homepage",
        "public_report_code",
        "public_share_code",
        "at_when",
        "calculation",
        "average_internet_nl_score",
        "total_endpoints",
        "total_issues",
        "high",
        "medium",
        "low",
        "ok",
        "high_endpoints",
        "medium_endpoints",
        "low_endpoints",
        "ok_endpoints",
        "total_url_issues",
        "url_issues_high",
        "url_issues_medium",
        "url_issues_low",
        "url_ok",
        "total_endpoint_issues",
        "endpoint_issues_high",
        "endpoint_issues_medium",
        "endpoint_issues_low",
        "endpoint_ok",
        "explained_high",
        "explained_medium",
        "explained_low",
        "explained_high_endpoints",
        "explained_medium_endpoints",
        "explained_low_endpoints",
        "explained_total_url_issues",
        "explained_url_issues_high",
        "explained_url_issues_medium",
        "explained_url_issues_low",
        "explained_total_endpoint_issues",
        "explained_endpoint_issues_high",
        "explained_endpoint_issues_medium",
        "explained_endpoint_issues_low",
    )

    ordering = ["-at_when"]
    readonly_fields = ["calculation"]

    save_as = True
