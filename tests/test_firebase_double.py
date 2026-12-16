import jwt

from app.services.firebase_auth import ISSUER_PREFIX, get_signing_key, google_signing_key
from tests.firebase_double import FirebaseDouble


def test_the_double_signs_tokens_with_firebase_claims_and_without_it_the_key_is_googles():
    firebase = FirebaseDouble()
    token = firebase.id_token(uid="uid-7", email="ana@example.com", name="Ana")

    header = jwt.get_unverified_header(token)
    claims = jwt.decode(
        token, firebase.signing_key(header["kid"]), algorithms=["RS256"], audience=firebase.project_id,
        issuer=ISSUER_PREFIX + firebase.project_id,
    )

    assert header["alg"] == "RS256"
    assert (claims["sub"], claims["email"], claims["email_verified"], claims["name"]) == ("uid-7", "ana@example.com", True, "Ana")
    assert "sub" not in jwt.decode(firebase.id_token(sub=None), options={"verify_signature": False})  # None quita el claim
    assert get_signing_key() is google_signing_key  # sin el override del fixture `firebase`
