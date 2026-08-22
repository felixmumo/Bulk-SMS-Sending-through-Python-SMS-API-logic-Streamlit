"""
streamlit_sms.py
Minimal Streamlit app that sends an SMS via the HostPinnacle API.

Run with:
    pip install streamlit requests
    streamlit run streamlit_sms.py
"""

import asyncio
import sys

# Windows-only fix: Streamlit's server (Tornado) can log a noisy but
# harmless "ConnectionResetError: [WinError 10054]" traceback whenever a
# browser tab disconnects (refresh, close, etc.). It does not affect app
# behavior, but this silences it by switching Windows to the Selector
# event loop instead of the default Proactor one.
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import re
import requests
import streamlit as st

# ============================================================
# STATIC CONFIG — hardcoded on purpose. Swap for your own if needed.
# ============================================================
SMS_API_URL = "https://smsportal.hostpinnacle.co.ke/api/sendsms/plain"
SMS_USERID = "greenlixtec"
SMS_PASSWORD = "Verhol2808bdgs"
SMS_SENDER_ID = "GREENLIXTEX"
SMS_API_KEY = "7ace91bcf2757f4718zsedactfv69b779955c34ad0c0d1471"

# ⚠️ This is a PLACEHOLDER example number, not a real phone. If you run
# this without changing it, the gateway may well accept the request
# successfully — but nobody actually receives anything, because
# 0712345678 isn't a real subscriber. Put in your own number to test.
DEFAULT_PHONE = "0712345678"
DEFAULT_MESSAGE = "Dear Parent, this is a test message from Mwana Track System. Thank you."


def normalize_phone(phone: str) -> str | None:
    """Normalize Kenyan numbers (0712... or +254712...) to 254712...."""
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("0"):
        digits = "254" + digits[1:]
    elif not digits.startswith("254"):
        digits = "254" + digits
    return digits if re.fullmatch(r"2547\d{8}", digits) else None


def send_sms(phone: str, message: str) -> dict:
    """
    Send an SMS via HostPinnacle. Always returns a result dict, never
    raises — includes full diagnostic info (status code, headers, raw
    body) regardless of success/failure, so failures are debuggable
    instead of just "it didn't work".
    """
    normalized = normalize_phone(phone)
    if not normalized:
        return {
            "success": False,
            "stage": "validation",
            "error": "Invalid phone number format — must normalize to 2547XXXXXXXX.",
            "http_status": None, "headers": None, "response": None,
        }

    payload = {
        "userid": SMS_USERID,
        "password": SMS_PASSWORD,
        "mobile": normalized,
        "msg": message,
        "senderid": SMS_SENDER_ID,
        "msgType": "text",
        "duplicatecheck": "true",
        "output": "json",
        "sendMethod": "quick",
    }
    headers = {
        "apikey": SMS_API_KEY,
        "cache-control": "no-cache",
        "content-type": "application/x-www-form-urlencoded",
    }

    try:
        resp = requests.post(SMS_API_URL, data=payload, headers=headers, timeout=30)
    except requests.RequestException as e:
        # Network-level failure — DNS, timeout, connection refused, SSL, etc.
        return {
            "success": False,
            "stage": "network",
            "error": f"Could not reach the SMS gateway: {e}",
            "http_status": None, "headers": None, "response": None,
        }

    text = resp.text or ""

    try:
        data = resp.json()
    except ValueError:
        data = {}

    # Defensive: `data["response"]` might not exist, might be None, or
    # might not be a dict, depending on what the gateway actually returns
    # for this account/request. Any of those used to raise AttributeError
    # in the previous version instead of failing gracefully.
    inner = data.get("response") if isinstance(data, dict) else None
    status = ""
    if isinstance(inner, dict):
        status = str(inner.get("status") or "")
    elif isinstance(data, dict):
        status = str(data.get("status") or "")

    text_lower = text.lower()
    is_success = (
        resp.ok
        and status in ("200", "success", "Success")
        or '"status":"success"' in text_lower
        or '"status":"200"' in text_lower
    )

    return {
        "success": bool(is_success),
        "stage": "gateway",
        "error": None if is_success else (text or f"HTTP {resp.status_code} with no body"),
        "http_status": resp.status_code,
        "headers": dict(resp.headers),
        "response": text,
    }


# ============================================================
# UI
# ============================================================
st.set_page_config(page_title="Send SMS — Mwana Track", page_icon="📩", layout="centered")

st.title("📩 Send SMS")
st.caption("Sends via the same HostPinnacle account used across the project.")

st.warning(
    "The phone field below is pre-filled with a **placeholder example number** "
    "(0712345678) — it is not a real subscriber. Replace it with an actual "
    "number you can check, or you'll see the gateway 'succeed' while nothing "
    "actually arrives anywhere.",
    icon="⚠️",
)

phone = st.text_input("Parent phone number", value=DEFAULT_PHONE, placeholder="0712345678")
message = st.text_area("Message", value=DEFAULT_MESSAGE, height=120)

if st.button("Send SMS", type="primary"):
    with st.spinner("Sending..."):
        result = send_sms(phone, message)

    if result["success"]:
        st.success("✅ Gateway accepted the message.")
    else:
        st.error(f"❌ Failed at **{result['stage']}** stage: {result['error']}")

    # Always shown, not just on failure — this is the actual diagnostic info.
    st.subheader("Diagnostics")
    col1, col2 = st.columns(2)
    col1.metric("HTTP Status", result["http_status"] or "—")
    col2.metric("Stage", result["stage"])

    st.markdown("**Raw response body**")
    st.code(result["response"] or "(empty — request may have failed before reaching the gateway)")

    if result["headers"]:
        with st.expander("Response headers"):
            st.json(result["headers"])

st.divider()
st.markdown(
    """
**If messages still aren't arriving after checking your response body above, check:**
1. **Account balance / credits** on your HostPinnacle dashboard — a depleted balance often still returns HTTP 200 with a "failed" status in the body, easy to miss without looking at the raw response.
2. **Sender ID approval** — `GREENLIXTEC` must be an approved, active sender ID on your account; an unapproved sender ID can silently drop messages.
3. **API key validity** — confirm it hasn't been rotated/revoked in the HostPinnacle dashboard.
4. **Network/firewall** — if `Stage: network` shows above, your machine can't reach `smsportal.hostpinnacle.co.ke` at all (corporate firewall, no internet, DNS issue).
"""
)