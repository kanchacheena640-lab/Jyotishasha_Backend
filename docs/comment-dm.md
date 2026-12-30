# Comment-to-DM: setup

A comment with a keyword on our Instagram or Facebook post gets the matching page link as a private message.
Keywords and links are managed at `/admin/comment-dm` on the website.

Webhook URL: `https://jyotishasha-backend.onrender.com/api/meta/comment-webhook`

## Render environment variables

| Variable | Value |
|---|---|
| `COMMENT_DM_ENABLED` | `true` (anything else = off) |
| `COMMENT_DM_VERIFY_TOKEN` | any long random text; the same text goes in Meta's webhook form |
| `COMMENT_DM_APP_SECRET` | App settings -> Basic -> App secret |
| `COMMENT_DM_IG_TOKEN` | from "Generate access tokens" |
| `COMMENT_DM_IG_USER_ID` | the id that "Meta se jodo / jaancho" shows once the token is set |
| `COMMENT_DM_FB_PAGE_ID`, `COMMENT_DM_FB_TOKEN` | Facebook only, second phase |

Never put these values in git or in a chat. Choose a token that never expires if Meta offers it; an expired token shows
up as error code 190 in the list on the admin page, and a new one must then be pasted in Render.

## Instagram

New Meta apps have only "Unified login" (or Facebook login); "Instagram login" is closed for them.

1. developers.facebook.com/apps -> Create app -> use case "Manage messaging & content on Instagram".
2. Customize -> API setup with Unified login -> connect the business portfolio that owns the Instagram account.
3. Permissions: `instagram_basic`, `instagram_manage_comments`, `instagram_manage_messages`.
4. Generate access tokens -> add the Instagram account -> put the token and the app secret in Render.
5. Configure webhooks -> the URL above and the verify token -> Verify and save -> subscribe to `comments`.
6. App settings -> Basic: privacy policy `https://www.jyotishasha.com/privacy-policy`. Then publish the app (Live).
7. `/admin/comment-dm` -> "Meta se jodo / jaancho" -> must say `instagram: jud gaya`.
8. Comment a keyword from a different, public account. The account's own comments are ignored on purpose.

App review: Meta's Instagram overview says Standard Access is enough for an app that serves only accounts you own.
Its webhook rules ask for Advanced Access for `comments`; self-hosted tools report that it works without. Step 8 settles
it for our account. If real comments never reach the list, request Advanced Access (App Review + Business Verification).

## Facebook Page

Needs `pages_messaging`, `pages_manage_metadata`, `pages_read_engagement` and a Page token, with the webhook object
"Page" subscribed to `feed`. Meta's private-reply page says a Standard Access app reaches only people with a role on
the app, so expect App Review for `pages_messaging` before the public gets messages.

## Meta's limits

One private reply per comment, within 7 days of it; 750 an hour on posts and reels. A second message is allowed only
after the person answers.
