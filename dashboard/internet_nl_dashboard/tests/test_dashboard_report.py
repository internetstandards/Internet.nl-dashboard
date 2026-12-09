# SPDX-License-Identifier: Apache-2.0
from datetime import datetime, timezone

from websecmap.organizations.models import Url
from websecmap.reporting.diskreport import retrieve_report
from websecmap.reporting.models import UrlReport
from websecmap.scanners_internet_nl_web.models import InternetNLV2Scan

from dashboard.internet_nl_dashboard.logic.urllist_dashboard_report import (
    create_dashboard_report,
    sum_internet_nl_scores_over_rating,
)
from dashboard.internet_nl_dashboard.models import Account, AccountInternetNLScan, UrlList


def test_dashboard_mail_report_includes_pq_key_exchange(db):
    account = Account.objects.create()
    urllist = UrlList.objects.create(account=account, scan_type="mail")
    url = Url.objects.create(url="mail.example")
    urllist.urls.add(url)
    scan = AccountInternetNLScan.objects.create(
        account=account, urllist=urllist, scan=InternetNLV2Scan.objects.create(type="mail_dashboard")
    )

    pq_field = "internet_nl_mail_starttls_tls_pqkexsupport"
    availability_field = "internet_nl_mail_starttls_tls_available"
    rating = {
        "ok": 1,
        "high": 0,
        "medium": 0,
        "low": 0,
        "not_testable": False,
        "not_applicable": False,
        "error_in_test": False,
        "is_explained": False,
        "comply_or_explain_explained_on": "",
        "comply_or_explain_explanation_valid_until": "",
    }
    UrlReport.objects.create(
        url=url,
        at_when=datetime.now(timezone.utc),
        calculation={
            "url": url.url,
            "ratings": {},
            "endpoints": [{"protocol": "dns_soa", "ratings": {pq_field: rating, availability_field: rating}}],
        },
    )

    report_id = create_dashboard_report(scan.id)
    calculation = retrieve_report(report_id, "UrlListReport")
    reported_ratings = calculation["urls"][0]["endpoints"][0]["ratings"]
    assert pq_field in reported_ratings, "The dashboard mail report should keep the PQ result from the URL report"


def test_sum_internet_nl_scores_over_rating():
    # a normal calculation:
    calculation = {
        "urls": [
            {
                "url": "acc.dashboard.internet.nl",
                "endpoints": [
                    {
                        "id": 4959,
                        "ratings": {
                            "internet_nl_web_overall_score": {
                                "type": "internet_nl_web_overall_score",
                                "explanation": "80 https://batch.internet.nl/site/acc.dashboard.internet.nl/200719/",
                            }
                        },
                    }
                ],
            },
            {
                "url": "acc.dashboard.internet.nl",
                "endpoints": [
                    {
                        "id": 4959,
                        "ratings": {
                            "internet_nl_web_overall_score": {
                                "type": "internet_nl_web_overall_score",
                                "explanation": "20 https://batch.internet.nl/site/acc.dashboard.internet.nl/200719/",
                            }
                        },
                    }
                ],
            },
        ]
    }

    assert sum_internet_nl_scores_over_rating(calculation) == 50

    # a calculation with error:
    # a normal calculation:
    calculation = {
        "urls": [
            {
                "url": "acc.dashboard.internet.nl",
                "endpoints": [
                    {
                        "id": 4959,
                        "ratings": {
                            "internet_nl_web_overall_score": {
                                "type": "internet_nl_web_overall_score",
                                "explanation": "error https://batch.internet.nl/site/acc.dashboard.internet.nl/200719/",
                            }
                        },
                    }
                ],
            },
            {
                "url": "acc.dashboard.internet.nl",
                "endpoints": [
                    {
                        "id": 4959,
                        "ratings": {
                            "internet_nl_web_overall_score": {
                                "type": "internet_nl_web_overall_score",
                                "explanation": "20 https://batch.internet.nl/site/acc.dashboard.internet.nl/200719/",
                            }
                        },
                    }
                ],
            },
        ]
    }

    assert sum_internet_nl_scores_over_rating(calculation) == 20

    # and no value at all:
    assert sum_internet_nl_scores_over_rating({"urls": []}) == 0
    assert sum_internet_nl_scores_over_rating({}) == 0
