from fastapi import APIRouter

from routes.retail import availability, progression, snapshot
from routes.runs import RunAnalytics

router = APIRouter()


@router.get("/funnel")
def get_funnel(run_id: str | None = None):
    scope = RunAnalytics(run_id)
    eligible, browsed, engaged, rate = progression(scope, snapshot(scope) is not None)
    return {
        **scope.selection,
        "stages": [
            {"stage": "eligible_visits", "count": eligible},
            {"stage": "browsed", "count": browsed},
            {"stage": "engaged_checkout", "count": engaged},
        ],
        "checkout_engagement_rate_pct": rate,
        "availability": {
            "ordered_visit_progression": availability(scope, "ordered_visit_progression", eligible is not None),
            "checkout_engagement": availability(scope, "checkout_engagement", rate is not None,
                                               "No fully observed, completed visits are eligible."),
        },
    }
