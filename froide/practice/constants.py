"""Single source of truth for the practice public body's identity.

Deliberately importless: upstream Froide modules import from
``froide.practice.predicates`` at module scope, and predicates imports
this, so nothing here may pull in Django models or settings.
"""

# The slug the seed command uses. Exclusions never key on this - they key
# on PRACTICE_MARKER_KEY in extra_data - but the seed and the request view
# both need a stable handle on the row.
PRACTICE_BODY_SLUG = "practice-authority"

# The address the responder container listens on. Changing this means
# updating the responder's PRACTICE_ADDRESS env var and re-running
# seed_practice_body (no DNS/TEM/route changes - same domain as real FOI
# mail, see Task 11).
PRACTICE_BODY_EMAIL = "practice@in.publicinformation.ie"

# The extra_data key every exclusion keys on.
PRACTICE_MARKER_KEY = "is_practice"

# Practice requests allowed per user account.
PRACTICE_REQUEST_LIMIT = 3
