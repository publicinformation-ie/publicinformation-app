INTERNAL_REVIEW_REQUESTED_TAG = "internal-review-requested"
APPEALED_TO_OIC_TAG = "appealed-to-oic"


def apply_ireland_workflow_tag(foirequest, tag: str) -> None:
    foirequest.tags.add(tag)
    foirequest.save()
