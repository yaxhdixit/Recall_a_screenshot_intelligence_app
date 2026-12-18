// Screenshot Memory — Google Apps Script webhook (free, no Cloud project).
//
// Setup (2 minutes):
// 1. Create a Google Sheet named "Screenshot Memory".
// 2. Extensions -> Apps Script. Delete the sample code, paste this file.
// 3. Set SECRET below to any random string (same value as
//    SHEETS_WEBHOOK_SECRET in the backend .env).
// 4. Deploy -> New deployment -> Web app.
//    Execute as: Me.  Who has access: Anyone.
// 5. Copy the web app URL into SHEETS_WEBHOOK_URL in the backend .env.
//
// Each POST appends one row to "All" and one to the category tab
// (created automatically). Headers are written on first use.

const SECRET = 'memory_for_a_reason';
const HEADERS = ['Captured At', 'Category', 'Summary', 'Amounts', 'Dates',
  'Links', 'Phones', 'Emails', 'IDs', 'Tags', 'Action Items',
  'Source App', 'Full Text'];

function doPost(e) {
  const data = JSON.parse(e.postData.contents);
  if (data.secret !== SECRET) {
    return ContentService.createTextOutput(JSON.stringify({ ok: false, error: 'bad secret' }))
      .setMimeType(ContentService.MimeType.JSON);
  }
  const row = [data.captured_at, data.category, data.summary, data.amounts,
    data.dates, data.links, data.phones, data.emails, data.ids, data.tags,
    data.action_items, data.source_app, data.full_text];
  appendRow_('All', row);
  if (data.category) appendRow_(data.category, row);
  return ContentService.createTextOutput(JSON.stringify({ ok: true }))
    .setMimeType(ContentService.MimeType.JSON);
}

function appendRow_(tabName, row) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName(tabName);
  if (!sheet) {
    sheet = ss.insertSheet(tabName);
    sheet.appendRow(HEADERS);
    sheet.setFrozenRows(1);
    sheet.getRange(1, 1, 1, HEADERS.length).setFontWeight('bold');
  }
  sheet.appendRow(row);
}
