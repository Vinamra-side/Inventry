"""Safe recovery screens. Never echo a failed request or database exception."""
from flask import jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException

MESSAGES = {
    400: ("We couldn’t process that request", "Open the page again and check the details before submitting."),
    401: ("Please sign in again", "Your session has ended. Sign in to continue."),
    403: ("Access restricted", "Your account doesn’t have access to this page or action. Contact your administrator if you need access."),
    404: ("Page not found", "This link may be outdated, or the record may no longer be available."),
    405: ("This action needs a form", "Open the original page and use its controls to continue."),
    408: ("The request timed out", "Check your connection. If you submitted a form, check the record before trying again."),
    409: ("Franchise changed", "The selected franchise changed while this form was open. Nothing was saved. Select the correct franchise and start again."),
    410: ("This page is no longer available", "Open your workspace to find the latest records."),
    413: ("File too large", "Choose a smaller file or upload fewer images at a time."),
    415: ("Unsupported file type", "Check the file format and choose a supported file."),
    422: ("Check your details", "Review the required fields and try again."),
    429: ("Too many requests", "Wait a few minutes before trying again."),
    500: ("Something went wrong", "We couldn’t finish your request. Please try again in a moment."),
    502: ("Connection interrupted", "The service didn’t respond correctly. Please try again in a moment."),
    503: ("Temporarily unavailable", "Saiko Inventory is having trouble connecting. Please try again shortly."),
    504: ("The server took too long", "The service hasn’t responded in time. Please check again shortly."),
}


def error_page(error):
    code = error.code or 500
    response = error.get_response()
    title, message = MESSAGES.get(code, MESSAGES[500] if code >= 500 else MESSAGES[400])
    if code == 400 and request.method == "POST" and not session.get("uid") and request.endpoint != "login":
        title, message = MESSAGES[401]
    if code == 429 and request.endpoint == "login":
        title, message = "Too many sign-in attempts", "Wait 10 minutes before signing in again."
    if code >= 500 and request.method == "POST":
        message = "We couldn’t confirm whether your changes were saved. Check the record before submitting again."
    if request.path.startswith("/api/"):
        response.set_data(jsonify(error=title, message=message, status=code).get_data())
        response.mimetype = "application/json"
        return response

    home = ("/", "Go to dashboard") if session.get("uid") else ("/login", "Sign in")
    primary, secondary = home, None
    if code == 409 and request.endpoint == "billing_setup":
        primary = ("/billing-setup", "Reopen setup")
    elif code == 409 and request.endpoint in {"do_account", "do_toggle", "do_change_role",
            "do_reset_password", "do_profile", "do_delete_id", "do_delete_franchise"}:
        primary, secondary = ("/?tab=team", "Return to Team"), home
    elif code == 401:
        primary = ("/login", "Sign in")
    elif code in (408, 500, 502, 503, 504) and request.method == "GET":
        primary = (None, "Try again")
        if request.path != home[0]:
            secondary = home
    response.set_data(render_template("error.html", code=code, title=title, message=message,
                                      primary=primary, secondary=secondary))
    response.mimetype = "text/html"
    return response


def register_errors(app):
    app.register_error_handler(HTTPException, error_page)
    # Flask logs unexpected exceptions before dispatching its 500 handler.
    app.register_error_handler(500, error_page)
