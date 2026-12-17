import re


OPERATIONS = {
    "GET /health/": (
        "Check API readiness",
        "Public. Checks whether Django can reach the database. Returns `200` with `status: ok` when "
        "ready or `503` with `status: unavailable` when the database cannot be reached.",
    ),
    "GET /auth/csrf/": (
        "Get a CSRF token",
        "Public. Returns `200` with a `csrf_token` and sets the CSRF cookie. Send the returned value "
        "in the `X-CSRFToken` header for sign-in, refresh, sign-out, password changes, and guest FAQ "
        "votes.",
    ),
    "POST /auth/login/": (
        "Sign in as a student or supporter",
        "Send the CSRF cookie and `X-CSRFToken` header. Use `login_type: STUDENT` with the 10-digit "
        "`student_id`, or `login_type: SUPPORTER` with `supporter_code`. Both require `password`. A "
        "`200` returns an access token, its lifetime, the account profile, and a new CSRF token. It "
        "also sets the HttpOnly refresh cookie. Invalid credentials return `401`, and rate limits "
        "return `429`.",
    ),
    "POST /auth/refresh/": (
        "Refresh the current session",
        "Send the `ticketing_refresh` cookie and `X-CSRFToken` header. No body is required. A `200` "
        "returns a new access token and the current account profile, and rotates the refresh cookie. "
        "A missing, expired, or revoked refresh token returns `401`.",
    ),
    "POST /auth/logout/": (
        "Sign out of the current session",
        "Send the `X-CSRFToken` header. No body is required. If present, the current refresh token is "
        "revoked and its cookie is cleared. An associated administrator session is also closed. "
        "Returns `204`.",
    ),
    "GET /auth/me/": (
        "Get the current account profile",
        "Requires a Bearer access token. A `200` returns the account ID, display name, first and last "
        "names, role, and capabilities. Name fields may be empty for older accounts with incomplete "
        "records. An invalid token returns `401`.",
    ),
    "GET /auth/admin-access/": (
        "Verify administrator access",
        "Requires an administrator Bearer access token bound to a valid administrator session. "
        "Returns `204` when access is allowed, `401` for an invalid token, or `403` when the account "
        "lacks permission.",
    ),
    "POST /auth/password/change/": (
        "Change the current account password",
        "Requires a Bearer access token and the `X-CSRFToken` header. Send `current_password` and "
        "`new_password`. Invalid input returns `400`. A `204` confirms the change, invalidates "
        "existing tokens, and requires a new sign-in.",
    ),
    "GET /catalog/systems/": (
        "List active university systems",
        "Requires authentication. Returns a paginated `200` response with the active systems "
        "available in the ticket routing form. Use a system's `id` when requesting its sections or "
        "submitting a ticket.",
    ),
    "GET /catalog/sections/": (
        "List active sections",
        "Requires authentication. Pass `system_id` to restrict the list to one university system. A "
        "`200` returns paginated sections whose parent system is also active. A malformed UUID "
        "returns `400`.",
    ),
    "GET /catalog/subsections/": (
        "List active subsections",
        "Requires authentication. Pass `section_id` to restrict the list to one section. A `200` "
        "returns paginated subsections. An empty list for a section means that no active subsection "
        "is available. A malformed UUID returns `400`.",
    ),
    "GET /catalog/assignees/": (
        "List eligible supporters for a route",
        "Requires authentication. Send `system_id` and `section_id`, with optional `subsection_id`. A "
        "`200` returns the IDs and names of active supporters on the eligible teams. An invalid route "
        "returns `400`. A valid route without eligible supporters returns an empty list.",
    ),
    "GET /tickets/": (
        "List and search tickets",
        "Requires authentication. Students use `mine`. Supporters can select `queue`, `team`, "
        "`individual`, or `mine`. Administrators can select `all`. Use `q` to search by title or "
        "ticket number, and combine it with status, dates, priority, route, or unread filters. "
        "Returns a paginated `200` limited to visible tickets. Invalid filters return `400`.",
    ),
    "POST /tickets/": (
        "Create a ticket",
        "Only students can create tickets. Send `system_id`, `section_id`, `subject`, and "
        "`body`. `subsection_id`, `assignee_id`, and `priority` are optional. Omitting an individual "
        "assignee routes the request to the team, and priority defaults to `NORMAL`. Upload files as "
        "repeated `attachments` fields in `multipart/form-data`. Returns `201` with the new ticket. "
        "An invalid route or upload returns `400`. Other authenticated roles receive `403`.",
    ),
    "GET /tickets/{}/": (
        "Get ticket details",
        "Pass the ticket UUID. A `200` returns the requester, team, current assignee, route, status, "
        "and the `allowed_actions` for the current user. A missing ticket or one outside the user's "
        "access scope returns `404`.",
    ),
    "GET /tickets/overview/": (
        "Get ticket counts by status",
        "Requires authentication. A `200` returns the total, open, closed, urgent, new, and waiting "
        "counts. For supporters these counts describe their work queue and exclude tickets they "
        "submitted themselves.",
    ),
    "GET /tickets/filter-options/": (
        "Get available ticket filters",
        "Requires authentication. A `200` returns IDs and names for systems, sections, subsections, "
        "teams, and assignees drawn from tickets visible to the current user.",
    ),
    "GET /tickets/upload-options/": (
        "Get ticket attachment limits",
        "Requires authentication. A `200` returns the maximum number of attachments and the byte "
        "limit for each allowed extension. These limits apply to both ticket creation and replies.",
    ),
    "GET /tickets/{}/messages/": (
        "Read the ticket conversation",
        "Requires access to the ticket. A `200` returns messages from oldest to newest, including "
        "their authors and attachments. The author can see the recipient's first read time in "
        "`read_at`. A missing or inaccessible ticket returns `404`.",
    ),
    "POST /tickets/{}/messages/": (
        "Send a ticket reply",
        "Requires `REPLY` in the ticket's `allowed_actions`. Send `body`, and use repeated "
        "`attachments` fields in multipart requests to upload files. The requester and authorized "
        "staff can read the reply. A `201` returns the new message. Invalid input returns `400`, a "
        "disallowed action `403`, and an inaccessible ticket `404`.",
    ),
    "POST /tickets/{}/messages/read/": (
        "Mark ticket messages as read",
        "Send `message_ids` containing up to 100 UUIDs. The API records only messages the caller can "
        "see and did not write. Repeated requests preserve the first read time. Returns `204` without "
        "a body, or `404` if the ticket is inaccessible.",
    ),
    "GET /tickets/{}/history/": (
        "Read the ticket history",
        "Requires access to the ticket. A paginated `200` returns visible events from oldest to "
        "newest, with each event's kind, actor, timestamp, and event-specific data. A missing or "
        "inaccessible ticket returns `404`.",
    ),
    "POST /tickets/{}/status/": (
        "Change ticket status",
        "Send the new `status`. The requester can close their ticket. Authorized supporters and "
        "administrators can apply permitted status transitions. A `200` returns the updated ticket, "
        "`403` indicates denied access, and `409` indicates an invalid transition.",
    ),
    "POST /tickets/{}/priority/": (
        "Change ticket priority",
        "An authorized supporter or administrator can send `priority` as `LOW`, `NORMAL`, `HIGH`, or "
        "`URGENT`. Returns `200` with the updated ticket. An invalid value returns `400` and a "
        "disallowed action returns `403`.",
    ),
    "POST /tickets/{}/assignment/": (
        "Assign a ticket within its current team",
        "Administrators can send the UUID of an active supporter on the current team in "
        "`assignee_id`. Send `null` to assign the ticket to the team. Returns `200` with the updated "
        "ticket, `400` for an ineligible assignee, or `403` for a disallowed action.",
    ),
    "GET /tickets/{}/assignees/": (
        "List assignees on the current ticket team",
        "Requires administrator assignment permission. A paginated `200` returns the UUIDs and names "
        "of active supporters on the current team. Use a returned UUID when assigning the ticket. An "
        "inaccessible ticket returns `404`.",
    ),
    "POST /tickets/{}/transfer/": (
        "Transfer a ticket to another route",
        "An authorized supporter or administrator can send the destination system and section IDs, "
        "with optional subsection and assignee IDs. A `reason` is required. Returns `204` after "
        "transfer and rechecks the previous team's access. An invalid destination or assignee returns "
        "`400`.",
    ),
    "GET /tickets/{}/feedback/": (
        "List feedback across ticket cycles",
        "The requester and administrators can read the ticket's feedback. A `200` returns ratings, "
        "comments, and tags for each cycle. Reopening preserves previous feedback. A disallowed "
        "action returns `403` and an inaccessible ticket returns `404`.",
    ),
    "PUT /tickets/{}/feedback/": (
        "Submit or update ticket feedback",
        "After closing a ticket, its student requester can send a `rating` from 1 to 5 and optional "
        "`comment` and `tags`. Returns `201` for new feedback, `200` for an update to the current "
        "cycle, or `409` if the ticket is still open.",
    ),
    "POST /tickets/{}/reopen/": (
        "Reopen a closed ticket",
        "The student requester can reopen a closed ticket up to two times. No body is required. A "
        "`204` starts another cycle while preserving earlier feedback and history. Returns `403` when "
        "the action is disallowed or `409` when the status or cycle limit prevents reopening.",
    ),
    "GET /tickets/{}/attachments/{}/download/": (
        "Download a ticket attachment",
        "Send the ticket and attachment UUIDs with a Bearer access token. The attachment must belong "
        "to a message visible on that ticket. A `200` returns the file with its download name and "
        "media type. A missing or inaccessible attachment returns `404`.",
    ),
    "GET /tickets/saved-replies/": (
        "Search saved replies",
        "Supporters can read personal replies and replies for their active teams. Administrators can "
        "read team replies. Optional `q`, `category`, and `ticket_id` filters narrow the paginated "
        "`200` response.",
    ),
    "POST /tickets/saved-replies/": (
        "Create a saved reply",
        "Send a title and body. Supporters create personal replies, and administrators must specify a "
        "team. A `201` returns the saved reply. Invalid input returns `400`, and a disallowed action "
        "returns `403`.",
    ),
    "GET /tickets/saved-replies/{}/": (
        "Get a saved reply",
        "Pass the saved reply UUID. A `200` returns the title, body, category, and team details "
        "within the caller's access scope. A missing or inaccessible reply returns `404`.",
    ),
    "PUT /tickets/saved-replies/{}/": (
        "Replace a saved reply",
        "Send the full set of required fields for the reply. Supporters can edit their personal "
        "replies and administrators can edit team replies. Returns `200` with the updated reply or "
        "`404` when it is missing or outside the caller's edit scope.",
    ),
    "PATCH /tickets/saved-replies/{}/": (
        "Update selected saved reply fields",
        "Pass the saved reply UUID and only the fields to change. Supporters can edit their personal "
        "replies and administrators can edit team replies. Returns `200` with the updated reply or "
        "`400` for invalid fields.",
    ),
    "DELETE /tickets/saved-replies/{}/": (
        "Delete a saved reply",
        "Pass the saved reply UUID. Supporters can delete their personal replies and administrators "
        "can delete team replies. Returns `204` without a body, or `404` for a missing or "
        "inaccessible reply.",
    ),
    "GET /faq/categories/": (
        "List public FAQ categories",
        "Public. A `200` lists categories with at least one published question. Use a category's "
        "`slug` to filter the question list.",
    ),
    "GET /faq/upload-options/": (
        "Get FAQ answer attachment limits",
        "Public. A `200` returns the available file extensions, maximum file size, and maximum "
        "attachment count for a FAQ answer.",
    ),
    "GET /faq/posts/": (
        "Search published FAQ questions",
        "Public. Use `q` to search question text, `category` for a category slug, or `featured` to "
        "filter featured questions. A paginated `200` includes each question's answer count and "
        "official answer indicator.",
    ),
    "GET /faq/posts/featured/": (
        "List featured homepage questions",
        "Public and usable directly with Try it out in Swagger. Category and search filters are "
        "optional. A `200` lists featured questions in display order. The question records are in "
        "`results`.",
    ),
    "GET /faq/posts/{}/": (
        "Get a published FAQ question",
        "Public. Pass the question slug. A `200` returns the full text, category, and display "
        "information. A missing or unpublished question returns `404`.",
    ),
    "GET /faq/posts/{}/answers/": (
        "List published answers to a question",
        "Public, with an optional Bearer token to identify the viewer's votes. A paginated `200` "
        "returns approved answers, with official answers first. A missing or unpublished question "
        "returns `404`.",
    ),
    "POST /faq/posts/{}/answers/": (
        "Submit an answer to a FAQ question",
        "An authenticated student or supporter can send `body` and optional multipart `attachments`. "
        "A `201` returns the new answer. Student answers are pending review. Supporter answers are "
        "official and published. A missing or unpublished question returns `404`.",
    ),
    "GET /faq/posts/{}/my-answers/": (
        "List my unpublished answers to a question",
        "Requires a Bearer access token and the question slug. A paginated `200` returns the current "
        "account's unpublished answers and their review status. A missing or unpublished question "
        "returns `404`.",
    ),
    "GET /faq/posts/{}/cover/": (
        "Get a public FAQ cover image",
        "Public. Pass the question slug. A `200` streams the cover file using its media type. A "
        "missing or unpublished question, or a question without a cover, returns `404`.",
    ),
    "GET /faq/answers/{}/": (
        "Get a published FAQ answer",
        "Public, with an optional Bearer token. Pass the answer UUID. A `200` returns the text, "
        "official answer indicator, attachments, and vote state. A missing or unpublished answer "
        "returns `404`.",
    ),
    "POST /faq/answers/{}/vote/": (
        "Upvote a FAQ answer",
        "Pass the answer UUID. Use a Bearer token or the guest voter cookie with the `X-CSRFToken` "
        "header. No body is required. A `200` returns the updated vote count and `viewer_has_voted`. "
        "Repeating the request does not add another vote. Voting on your own answer returns `403`.",
    ),
    "PUT /faq/answers/{}/vote/": (
        "Ensure a FAQ answer is upvoted",
        "Pass the answer UUID with a Bearer token or the guest voter cookie and `X-CSRFToken`. This "
        "idempotent operation returns `200` with the vote state and count. A missing or unpublished "
        "answer returns `404`.",
    ),
    "DELETE /faq/answers/{}/vote/": (
        "Remove a FAQ upvote",
        "Pass the answer UUID with a Bearer token or the guest voter cookie and `X-CSRFToken`. A "
        "`200` returns the updated count and `viewer_has_voted: false`. Repeating the request does "
        "not decrease the count again.",
    ),
    "GET /faq/attachments/{}/download/": (
        "Download a public FAQ attachment",
        "Public. Pass the attachment UUID. A `200` streams the file when both the answer and its "
        "question are published. A removed file or unpublished content returns `404`.",
    ),
    "GET /notifications/": (
        "List notifications for the current account",
        "Requires a Bearer token. Use optional `unread` to filter by read state. A paginated `200` "
        "returns notifications with their timestamp, title, and ticket link. Only notifications for "
        "tickets the account can currently access are included.",
    ),
    "GET /notifications/unread-count/": (
        "Count unread notifications",
        "Requires a Bearer token. A `200` returns `unread_count` for the current account and can be "
        "used for a notification badge.",
    ),
    "POST /notifications/{}/read/": (
        "Mark a notification as read",
        "Requires a Bearer token and the notification UUID. No body is required. A `200` returns the "
        "notification with its first read timestamp. An unavailable notification or an inaccessible "
        "associated ticket returns `404`.",
    ),
    "POST /notifications/read-all/": (
        "Mark all visible notifications as read",
        "Requires a Bearer token. No body is required. Marks all visible notifications for the "
        "current account as read. A `200` returns the remaining unread count.",
    ),
    "GET /admin/analytics/overview/": (
        "Get administrator dashboard metrics",
        "Requires an administrator with a valid bound session. Optional `date_from` and `date_to` use "
        "`YYYY-MM-DD`. A `200` returns ticket counts, status and priority breakdowns, daily trends, "
        "and feedback metrics. The default range is 30 days and the maximum is 366.",
    ),
    "GET /admin/analytics/reviews/": (
        "List written feedback for the administrator dashboard",
        "Requires an administrator with a valid bound session. Use optional `date_from` and `date_to` "
        "for an inclusive range. A paginated `200` returns submitted ratings and written feedback. An "
        "invalid date or range returns `400`.",
    ),
    "GET /admin/audit/": (
        "List administrator audit events",
        "Requires an administrator with a valid bound session. A paginated `200` returns "
        "administrative actions with their actor, operation type, entity ID, and timestamp. A caller "
        "without permission receives `403`.",
    ),
}


def document_operations(result, generator, request, public):
    for path, methods in result["paths"].items():
        route = re.sub(r"\{[^/]+\}", "{}", path.removeprefix("/api/v1"))
        for method, operation in methods.items():
            if details := OPERATIONS.get(f"{method.upper()} {route}"):
                operation["summary"], operation["description"] = details
    return result
