# Comment-to-DM: setup

A comment with a keyword on our Instagram or Facebook post gets the matching page link as a private message.
Keywords and links are managed at `/admin/comment-dm` on the website.

Webhook URL: `https://jyotishasha-backend.onrender.com/api/meta/comment-webhook`

## Render environment variables

| Variable | Value |
|---|---|
| `COMMENT_DM_ENABLED` | `true` (anything else = off) |
| `COMMENT_DM_VERIFY_TOKEN` | any long random text; the same text goes in Meta's webhook form |
| `COMMENT_DM_IG_USER_ID` | Instagram professional account id (17 digits) shown beside the account in the dashboard |
| `COMMENT_DM_IG_TOKEN` | from "Generate access tokens" |
| `COMMENT_DM_IG_APP_SECRET` | "Instagram app secret" on the same page |
| `COMMENT_DM_FB_PAGE_ID`, `COMMENT_DM_FB_TOKEN`, `COMMENT_DM_FB_APP_SECRET` | Facebook only, second phase |

Never put these values in git or in a chat. Instagram tokens last 60 days; the server renews its own every week.

## Instagram

1. developers.facebook.com/apps -> Create app -> use case "Manage messaging & content on Instagram".
2. Customize -> API setup with Instagram login. Permissions: `instagram_business_basic`,
   `instagram_business_manage_comments`, `instagram_business_manage_messages`.
3. Generate access tokens -> add the Instagram account -> copy the token and the app secret into Render.
4. Configure webhooks -> the URL above and the verify token -> Verify and save -> subscribe to `comments`.
5. App settings -> Basic: privacy policy `https://www.jyotishasha.com/privacy-policy`. Then publish the app (Live).
6. `/admin/comment-dm` -> "Meta se jodo / jaancho" -> must say `instagram: jud gaya`.
7. Comment a keyword from a different, public account. The account's own comments are ignored on purpose.

App review: Meta's Instagram overview says Standard Access is enough for an app that serves only accounts you own.
Its webhook rules ask for Advanced Access for `comments`; self-hosted tools report that it works without. Step 7 settles
it for our account. If real comments never reach the list, request Advanced Access (App Review + Business Verification).

## Facebook Page

Needs `pages_messaging`, `pages_manage_metadata`, `pages_read_engagement` and a Page token, with the webhook object
"Page" subscribed to `feed`. Meta's private-reply page says a Standard Access app reaches only people with a role on
the app, so expect App Review for `pages_messaging` before the public gets messages.

## Meta's limits

One private reply per comment, within 7 days of it; 750 an hour on posts and reels. A second message is allowed only
after the person answers.
