A full-featured Telegram bot for Paperless-NGX document management. Upload documents and photos, search your archive with full-text search, manage metadata (tags, correspondents, document types), review your inbox, and download files -- all within Telegram. Features duplicate detection, pagination, and health endpoint.

## Updating from 0.6.1

**Allowed Telegram User IDs** is now required. Before, an empty list let every Telegram user reach your documents. Now the bot does not start without a list.

If the field is empty, fill it in and save before you update. Otherwise Runtipi stops the update and names the field. If the list is already set, you do not have to do anything.
