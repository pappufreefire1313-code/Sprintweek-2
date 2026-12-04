"""
Complaint History (User Story #9 - Pappu Yadav).

Routes
------
GET /my-complaints
    The logged-in citizen's complaints, newest first, with:
      * a summary of how many complaints are in each status
      * optional filters  ?status=Pending  ?category=Road
      * pagination        ?page=2   (PER_PAGE complaints per page)
GET /my-complaints/<id>
    Full details of one complaint. Only the owner can see it; anyone else
    gets 404 (not 403) so complaint ids of other users are not revealed.

Coordination notes
------------------
* Who is logged in comes from session["user_id"]. The login route is not
  built yet: whoever builds it (Shailesh) must set session["user_id"] = <id>
  after a successful login. Until then these pages redirect to /login.
* Uses the shared DB helper attached in create_app (or app.db if added).
"""

import logging
import math

from flask import (Blueprint, abort, current_app, redirect, render_template,
                   request, session, url_for)

complaint_history_bp = Blueprint("complaint_history", __name__)

log = logging.getLogger(__name__)

PER_PAGE = 10
STATUSES = ["Pending", "In Progress", "Resolved", "Rejected"]
CATEGORIES = ["Road", "Water", "Electricity", "Waste", "Safety", "Other"]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _get_db_connection():
    try:
        from app.db import get_db_connection  # future shared module
        return get_db_connection()
    except ImportError:
        return current_app.get_db_connection()


def _current_user_id():
    """The logged-in user's id, or None."""
    user_id = session.get("user_id")
    try:
        return int(user_id) if user_id is not None else None
    except (TypeError, ValueError):
        return None


def _login_redirect():
    return redirect(f"/login?next={request.full_path.rstrip('?')}")


def _page_number(raw):
    try:
        return max(int(raw), 1)
    except (TypeError, ValueError):
        return 1


def _status_css(status):
    """CSS class for a status badge, e.g. 'In Progress' -> 'status-in-progress'."""
    return "status-" + (status or "pending").lower().replace(" ", "-")


def get_complaint_history(cursor, user_id, status=None, category=None, page=1):
    """Return (complaints, total_matching) for one user's page of history."""
    where = ["user_id = %s"]
    params = [user_id]
    if status:
        where.append("status = %s")
        params.append(status)
    if category:
        where.append("category = %s")
        params.append(category)
    where_sql = " AND ".join(where)

    cursor.execute(f"SELECT COUNT(*) AS total FROM COMPLAINTS WHERE {where_sql}",
                   tuple(params))
    total = cursor.fetchone()["total"]

    cursor.execute(
        "SELECT id, title, category, status, created_at, resolved_at "
        f"FROM COMPLAINTS WHERE {where_sql} "
        "ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        tuple(params) + (PER_PAGE, (page - 1) * PER_PAGE))
    return cursor.fetchall(), total


def get_status_summary(cursor, user_id):
    """Return {status: count} for all of a user's complaints."""
    cursor.execute("SELECT status, COUNT(*) AS n FROM COMPLAINTS "
                   "WHERE user_id = %s GROUP BY status", (user_id,))
    return {row["status"] or "Pending": row["n"] for row in cursor.fetchall()}


def get_complaint_for_user(cursor, complaint_id, user_id):
    """Return one complaint if it belongs to user_id, else None."""
    cursor.execute(
        "SELECT c.id, c.title, c.description, c.category, c.status, "
        "c.photo_url, c.latitude, c.longitude, c.severity, "
        "c.created_at, c.resolved_at, w.name AS ward_name "
        "FROM COMPLAINTS c LEFT JOIN WARDS w ON w.id = c.ward_id "
        "WHERE c.id = %s AND c.user_id = %s",
        (complaint_id, user_id))
    return cursor.fetchone()


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@complaint_history_bp.route("/my-complaints")
def my_complaints():
    user_id = _current_user_id()
    if user_id is None:
        return _login_redirect()

    # Unknown filter values are ignored rather than passed to the query.
    status = request.args.get("status", "")
    status = status if status in STATUSES else ""
    category = request.args.get("category", "")
    category = category if category in CATEGORIES else ""
    page = _page_number(request.args.get("page"))

    conn = cursor = None
    try:
        conn = _get_db_connection()
        cursor = conn.cursor(dictionary=True)
        summary = get_status_summary(cursor, user_id)
        complaints, total = get_complaint_history(cursor, user_id, status,
                                                  category, page)
    except Exception:
        log.exception("Loading complaint history failed")
        return render_template("citizen/complaint_history.html", error=True,
                               complaints=[], summary={}, statuses=STATUSES,
                               categories=CATEGORIES, status="", category="",
                               page=1, pages=1, total=0, total_all=0,
                               status_css=_status_css), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()

    pages = max(math.ceil(total / PER_PAGE), 1)
    if page > pages:
        return redirect(url_for("complaint_history.my_complaints",
                                status=status or None,
                                category=category or None, page=pages))

    return render_template(
        "citizen/complaint_history.html", error=False,
        complaints=complaints, summary=summary, statuses=STATUSES,
        categories=CATEGORIES, status=status, category=category,
        page=page, pages=pages, total=total,
        total_all=sum(summary.values()), status_css=_status_css)


@complaint_history_bp.route("/my-complaints/<int:complaint_id>")
def complaint_detail(complaint_id):
    user_id = _current_user_id()
    if user_id is None:
        return _login_redirect()

    conn = cursor = None
    try:
        conn = _get_db_connection()
        cursor = conn.cursor(dictionary=True)
        complaint = get_complaint_for_user(cursor, complaint_id, user_id)
    except Exception:
        log.exception("Loading complaint %s failed", complaint_id)
        abort(500)
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()

    if complaint is None:
        abort(404)
    return render_template("citizen/complaint_detail.html",
                           complaint=complaint, status_css=_status_css)
