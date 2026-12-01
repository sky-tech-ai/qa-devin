from typing import TypedDict


class QATest(TypedDict):
    test_name: str
    user_prompt: str
    # Which QA login the session uses (a key of "accounts" in ENVIRONMENTS,
    # run_qa_devin.py).
    account: str


# The QA login most sessions share. Logging out (POST /api/logout) revokes the
# user's tokens on the server for every session, so a test that logs out while
# others are logged in as the same user breaks them with 401s mid-run. Any test
# that logs out, changes or resets its own password, or otherwise invalidates
# its own sessions must use a dedicated account of its own (one per test: two
# such tests sharing an account would break each other).
SHARED_ACCOUNT = "shared"


QA_PREAMBLE = f"""\
Your job is to do QA testing on the {{url}} website.
Please follow the instructions below and make sure every line which starts with "CHECK" is working as expected.
If it is not then you should abort and send message to the user saying what went wrong. No need to send a message if it is working as expected.
After you finish each section (and each Part, if there are several), send a one-line progress message, e.g. "Progress: finished Rename Section, 4/4 CHECKs passed". Don't wait for a reply.

## Cleanup (always)
Before you send the final result, archive every case you created in this session, even if a CHECK failed or you aborted early:
- Use the External API ({{external_api_specs_url}}) with the bearer token from the {{api_key_secret}} secret: `PATCH /cases/{{{{caseId}}}}/archive` for each case you created. Skip cases the test already archived.
- Only archive cases you created in this session. Never archive other cases.
- If archiving fails, include the error in the final message. It does not change whether the test passed.
- Put the ids of the cases you archived (including ones the test archived) in 'archived_cases'.

## Final result
When you are done, you MUST use Devin's structured output feature (not a file, not a chat message) with:
- 'success': true only if every CHECK passed.
- 'summary': one short sentence, max 150 characters, e.g. "3 of 4 checks passed; archived cases still appear in GET /cases".
- 'checks': one entry per CHECK you ran: 'name' (what was checked, max 60 characters), 'passed' (boolean), 'details' (if it failed: what happened, max 150 characters, no ids or timestamps unless they matter; empty string if it passed), 'part' (empty string unless told otherwise).
- 'archived_cases': the ids of the cases you archived.
Keep it short: the result is shown in Slack.
"""

DEVIN_QA_LOGIN_INSTRUCTIONS = """\
For basic HTTP authentication, use the username:password from the {basic_auth_secret} secret. Log in using the email ({user_email_secret}) and password ({user_password_secret}) from your secrets.
"""

INBOX_INSTRUCTIONS = """\
## Reading the QA inbox
Mail sent to any address @{inbox_domain} is stored as raw MIME files in the S3 bucket {inbox_bucket} (region {inbox_region}), under the inbox/ prefix. Read it with the AWS CLI (run `pip install awscli` if `aws` is missing), with AWS_ACCESS_KEY_ID from the {inbox_key_id_secret} secret and AWS_SECRET_ACCESS_KEY from the {inbox_secret_key_secret} secret:
- Newest files first: `aws s3api list-objects-v2 --bucket {inbox_bucket} --prefix inbox/ --region {inbox_region} --query 'reverse(sort_by(Contents,&LastModified))[:20].[Key,LastModified]' --output text`
- Read one: `aws s3 cp s3://{inbox_bucket}/<key> - --region {inbox_region}`
- An email is yours only if its `To:` header is exactly the address you used. Decode the body (it may be quoted-printable or base64; Python's `email` module handles both) before looking for a code or link.
- Mail can take up to 2 minutes to arrive; check every 15 seconds. If it hasn't arrived after 2 minutes, the CHECK that needs it fails.
- Use a fresh address (random suffix) for every email you wait for, so old mail can't match.
"""

DOCLIST_TEST_SETUP = f"""\
## Test Setup Requirements
- Log in to the app.
- Download the zip archive from {{johndoejunior_zip_url}}, extract it
- Take the bearer token from {{api_key_secret}} secret and use it to authenticate with the External API: {{external_api_specs_url}}.
- Create a new case using the External API: {{external_api_specs_url}}.
- Upload files to the case using the External API: {{external_api_specs_url}}.
- Keep making requests to chat-status for this case in 30 second intervals and CHECK: the chat status is "COMPLETE". Timeout is 15 minutes.
- Log in to the app.
- Open the case in the app.
- Click "Launch Sky" button

Page-count badges in the document list belong to individual sections, not categories. Do not require category-level page totals.
"""

# Common CHECK patterns
CHECK_PERSISTENCE = "CHECK persistence after page refresh"
CHECK_ORDER_PERSISTS = "CHECK order persists after refresh"
CHECK_PAGE_COUNT_UPDATES = "CHECK section page counts update"
CHECK_CONFIRMATION_DIALOG = "CHECK confirmation dialog appears"
CHECK_SELECTION_CLEARS = "Selection clears after"


def create_qa_test(test_name: str, user_prompt: str, account: str = SHARED_ACCOUNT) -> QATest:
    user_prompt = QA_PREAMBLE + "\n\n" + user_prompt
    return {
        "test_name": test_name,
        "user_prompt": user_prompt,
        "account": account,
    }


# Individual tests. Selectable by name with --tests, but by default they run
# combined (see QA_TESTS at the bottom) so fewer cases are created in parallel.
SINGLE_TESTS: list[QATest] = [
    create_qa_test(
        test_name="test-cases",
        user_prompt=f"""
## Objective
Test creating a case, uploading documents (duplicate detection, a password-protected PDF, reprocessing), chat staying within the case, finding the case and documents with global search and archiving the case, first through the Sky External API and then through the app UI the way a user does it. Then test the Settings and Billing pages, and finally the login, logout, password reset and registration forms.

## Part 1: External API
You should test Sky External API: {{external_api_specs_url}}
Take the bearer token from {{api_key_secret}} secret and use it to authenticate with the API.
You need to:
- Create a new case. dateOfLoss и dateOfBirth should be in ISO format.
- CHECK: You see the case in the list.
- Upload this PDF document {{sample_pdf_url}} to this case
- CHECK: You see the document in the list.
- Make a request to chat-status for this case in 30 second intervals and CHECK: the chat status is "COMPLETE". Timeout is 10 minutes.
- If the chat status is not "COMPLETE" after 10 minutes, abort and send a message to the user saying what went wrong.
- After the chat status is "COMPLETE", archive the case using the API.
- CHECK: You don't see the case in the list anymore.

## Part 2: App UI
{DEVIN_QA_LOGIN_INSTRUCTIONS}
- Download {{sample_pdf_url}} to your machine.
- Log in to the app and go to the "Cases" page. If a welcome screen or tour shows up, dismiss it ("Skip to Dashboard", "Skip Tour", "Skip for Now").
- Click "+ Case". In the "Create Case" dialog enter the Case Name "QA UI Case <6 random digits>" and leave the other fields empty, except Referencing below.
- Turn the "Referencing" switch on (if it is off). If a "Reference Prefix (Optional)" field appears, leave it empty.
- CHECK a "Preview" shows an example reference number. It may use placeholders such as "CaseName" (replaced by a prefix generated from the case name) or "FileName" (replaced by the document's file name), e.g. "CaseName-000001-FileName". Note it as PREVIEW_NUMBER.
- Click "Continue" (and "Continue" again on the document handling step, keeping "Automatic"; if a "Possible Duplicates" step appears, click "Create Case").
- CHECK the dialog closes and the new case's page opens with its name as the title.
- In the "Drag & drop documents, images, or audio files" area, click "Choose..." and upload the downloaded PDF.
- CHECK the document appears in the case's file list.
- Wait for processing (up to 10 minutes, checking every 30 seconds).
- CHECK the document's status badge turns green ("Processed" on hover) and the "Launch Sky" button becomes enabled.

### Referencing (Bates numbering)
From here to the end of the test, this overrides the "abort" rule above: if a CHECK fails, record it and continue with the next step. Only abort if the app is unusable.
- CHECK a banner says "1 of 1 file still needs a referencing decision" with "Apply All" and "Skip All" buttons.
- Click "Apply All". CHECK an "Apply Reference Numbers?" dialog says it will stamp 1 document and that stamping is permanent. Click "Apply Referencing".
- CHECK the file's "Ref #" column shows a reference number within 5 minutes (checking every 30 seconds; it may briefly show "Stamping" first), in PREVIEW_NUMBER's format with the placeholders filled in (e.g. "CaseName-000001-FileName" becomes something like "QUC-12-000001-sample"), and the banner is gone. Note the number as REF_NUMBER.
- Click "Launch Sky".
- CHECK the case workspace opens with the document in the doc list.
- Open the document's first page in the viewer. CHECK REF_NUMBER is stamped on the page image (usually near a corner).
- Go back to the case page. Open the file's ⋮ actions menu and choose "Remove Referencing".
- CHECK a "Remove Reference Numbers?" dialog appears. Click "Remove Referencing".
- CHECK within 5 minutes the number is gone from "Ref #" (it may briefly show "Removing") and the "1 of 1 file still needs a referencing decision" banner is back.
- Click "Skip All". CHECK "Ref #" shows "Skipped" and the banner is gone.

### Duplicate Upload
- Upload the same PDF to this case again (dropzone → "Choose...").
- CHECK a "Duplicate Content Detected" dialog says the file has identical content to a document already in this case, and names it under "File matching existing document:".
- Click "Cancel". CHECK the case still has exactly 1 file.

### Password-Protected PDF
- On your machine, create a password-protected copy of the PDF named "qa-locked.pdf" with the password "qa-pass-123", e.g. `qpdf --encrypt qa-pass-123 qa-pass-123 256 -- sample.pdf qa-locked.pdf` (or `pip install pypdf` and encrypt it with pypdf).
- Upload "qa-locked.pdf" to this case. Wait for it to finish its first processing step (up to 3 minutes).
- CHECK the file shows a locked (key) badge, and a banner says "1 file is locked with a password" with a "Start Unlocking" button.
- Click "Start Unlocking" (or the file's "Unlock" button). CHECK an "Unlock File" dialog asks for the "File Password".
- Enter "wrong-password" and click "Unlock". CHECK the dialog says "That password didn't work — the file is still locked. Try another one."
- Enter "qa-pass-123" and click "Unlock".
- CHECK the file starts processing and, within 10 minutes (checking every 30 seconds), its badge turns green ("Processed" on hover).

### Reprocess a Document
- On the original PDF's row: ⋮ ("More actions") → "Reprocess". If a "Reprocess Document" dialog appears, keep "Preserve Original Structure" and click "Reprocess".
- CHECK a "Reprocessing started" toast appears or the file's badge shows a processing step (both may be brief), and within 10 minutes the badge is green ("Processed") again.

### Chat Stays Within the Case
- Click "Launch Sky" and open the Chat tab. Ask "What injuries did John Doe have?" and wait for the answer.
- CHECK the answer says this case has no information about John Doe (this case only contains the sample PDF) and cites no John Doe documents.
- Go back to the case page.

### Global search
- Go to the "Cases" page. Click on an empty area of the page (not an input), then press Ctrl+K (Cmd+K on a Mac).
- CHECK a search dialog opens with a focused "Search" input.
- Type the full case name ("QA UI Case <your 6 digits>") and wait 2 seconds.
- CHECK a "Cases" group lists exactly one result: your case, with the matched text highlighted and "2 files" in its details line.
- Replace the text with "sample" and wait 2 seconds. CHECK a "Documents" group lists PDF files named like "sample", each with its case name and a details line (e.g. "1 page · Uploaded … · By …").
- If a "Show More Documents" link is shown below the documents, click it. CHECK only documents are listed now, under a "Documents" badge; click the badge to go back to all results. (If there is no such link, there are 10 or fewer matches; skip this.)
- Replace the text with "zzqa nomatch <your 6 digits>" and wait 2 seconds.
- CHECK the dialog shows "No results found".
- Press Escape. CHECK the search dialog closes.
- Click the magnifying glass icon in the top header. Type the case name again and click your case in the results.
- CHECK the case page opens in a new browser tab with the case name as the title. Close that tab and go back to the first tab.

### Archive
- Go back to the case page, click the ⋮ ("More actions") button next to the case title, choose "Archive" and confirm with "Archive".
- CHECK the app returns to the Cases list and the case is no longer listed.
- Press Ctrl+K and search for the full case name again (wait 2 seconds).
- CHECK the dialog shows "No results found" (archived cases are not searchable). Press Escape.

## Part 3: Settings and Billing
Open Settings from the avatar menu in the top-right corner ("Settings"). Rules for this part:
- Settings are shared with other QA sessions running at the same time. Only make the changes listed below, and undo each one in the same step.
- On the Billing page never click a plan button ("Choose Pro", "Get Premium", "Downgrade", "Continue with Flex", "Confirm Upgrade") or "Open Billing Portal". They change the real subscription.
- Do not change Language, Organization, Referencing or Knowledge settings.

### Navigation
- CHECK the settings menu shows "Account", "Appearance", "Organization", "Team", "Categories", "Knowledge", "Reports", "Referencing", "Billing", "Analytics", "Developers" and "Archive". If some are missing, list them in the details (the QA user may not be an Admin).
- Click each of those menu items once. CHECK every page opens with its heading and no error message.

### Account
- On "Account", note the current "Full Name". Append " QA" to it and click "Save".
- CHECK the button shows "Saved". Refresh the page. CHECK the name still ends with " QA".
- Put the original name back and click "Save". CHECK it shows "Saved" with the original name.
- Under "Theme (Beta)", note which of "Light" / "Dark" / "System" is selected, then click "Dark".
- CHECK the app switches to a dark background (a "Theme updated" toast shows for only 2 seconds; don't wait for it).
- Refresh the page. CHECK it is still dark.
- Click the originally selected option again. CHECK the app goes back to how it looked before.

### Team
- On "Team" ("Members" tab), click "Invite". Enter Email "qa+invite-<6 random digits>@example.com", Name "QA Invite", keep Role "Member" and click "Invite".
- CHECK a "Success" step says "The invitation was successfully sent." Click "Close".
- CHECK the members list shows that email with "Invitation sent".
- Click the X on that row. CHECK a "Cancel Invite" dialog names the email. Click "Cancel" (the red button).
- CHECK the invite is no longer in the list.

### Categories
- On "Categories", CHECK category cards are listed.
- Click "Category". CHECK a "Create Category" dialog opens at "Step 1 of 4" with "Category Name" and "Definition". Click "Cancel" (do not create a category: categories affect document classification for every case).

### API Keys
- On "Developers", click "API Key". Enter "QA Key <6 random digits>" as "API Key Name" and click "Create".
- CHECK a "Your API Key" view shows the full key with the warning "Please copy this key now. You won't be able to see it again." Copy the key, then click "Close".
- CHECK the key is listed with its name and an "Active" badge.
- Using the External API with that new key as the bearer token: `GET /cases`. CHECK it returns 200.
- On the key: "More actions" → "Delete". CHECK a "Delete API Key" dialog appears. Click "Delete".
- CHECK the key is gone from the list (an "API key deleted successfully" toast may show briefly).
- Call `GET /cases` with the deleted key again. CHECK it is rejected (401 or 403).

### Archive
- On "Archive" ("Cases" tab), CHECK the "QA UI Case <your 6 digits>" case you archived in Part 2 is listed, with an "Archived Date" and "Archived by".
- Hover its row and click "Restore", then "Restore" in the "Restore Case" dialog.
- CHECK the case is gone from the Archive list and shows up again on the "Cases" page.
- Archive it again (case page → ⋮ "More actions" → "Archive" → "Archive"). CHECK it is no longer on the Cases page.

### Billing
- On "Billing", CHECK the page shows "Manage your subscription, billing, and track usage" and usage counters "Pages Processed", "Cases Created" and "Documents Uploaded" with numbers.
- If plan cards ("Flex" / "Pro" / "Premium") are shown, CHECK exactly one has a "Current" badge. Do not click any plan button.

## Part 4: Login, Logout and Account Forms
Do this part last: it logs you out.
- Click the avatar in the top-right corner and choose "Log Out".
- CHECK you land on the "Login" page.
- Click "Log In" with both fields empty. CHECK the form shows "Email should be example@site.com" and "Please enter the password", and you stay on the page.
- Enter the QA user's email with the password "wrong-password-QA-1" and click "Log In". CHECK "Email or password incorrect" is shown and you stay on the page.
- Click "Forgot password?". CHECK a "Reset Password" page asks for "Email". Enter the QA user's email and click "Reset Password".
- CHECK the page confirms a password reset link was emailed to that address ("We've emailed <email> …" or "If an account exists for <email>, we've emailed …"). (This doesn't change the password. Don't open the email.) Click "Log In".
- Click "Create Account". Click "Continue" without filling anything in.
- CHECK the form shows field errors (e.g. "This field cannot be empty" / "Email should be example@site.com") and "You must agree to the Terms and Conditions and Privacy Policy". Do not submit the form.
- Go back to the login page and log in with the correct email and password.
- CHECK you land on the app's "Cases" page.

### New Team Member: Invite, First Login, Password Reset
This creates a real (throwaway) user in the organization. Whatever happens, finish with the cleanup at the end of this section: never leave the member active.

{INBOX_INSTRUCTIONS}
- Settings → "Team" → "Invite". Email: "qa+member-<6 random digits>@{{inbox_domain}}" (MEMBER_EMAIL), Name: "QA Member", Role: "Member". Click "Invite".
- CHECK the "Success" step says "The invitation was successfully sent." Click "Close".
- Read the newest email to MEMBER_EMAIL from the QA inbox. CHECK it arrives within 2 minutes and contains a temporary password.
- Log out. Log in with MEMBER_EMAIL and the temporary password.
- CHECK a "Create New Password" page appears. Enter "QaMember!<6 random digits>a" as the new password (all rules in the checklist should turn green) and click "Continue".
- CHECK you land in the app signed in as QA Member (the avatar menu shows "QA Member").
- Log out. On the login page click "Forgot password?", enter MEMBER_EMAIL and click "Reset Password".
- Read the newest email to MEMBER_EMAIL. CHECK it contains a link to the app's reset page with a `resetCode` parameter.
- Open that link. Enter MEMBER_EMAIL and a new password "QaReset!<6 random digits>b", and submit.
- CHECK the reset succeeds, then log in with MEMBER_EMAIL and the new password. CHECK you land in the app as QA Member.
- Cleanup (always, even if a CHECK above failed): log out, log in as the QA user, go to Settings → "Team". On MEMBER_EMAIL's row click the trash icon ("Remove User") and confirm "Deactivate" in the "Deactivate Team Member" dialog. (Deactivating an active member removes them from the organization completely.)
- CHECK MEMBER_EMAIL is no longer listed.
        """,
        # Logs out (Part 4 and the new member flow): own account, see SHARED_ACCOUNT.
        account="logout-cases",
    ),
    create_qa_test(
        test_name="test-doclist",
        user_prompt=f"""
## Objective
Test the main document list flows: organize sections and categories, find sections, rotate a section, extract (move) and delete selected pages, review an AI category definition, split and merge sections, rename, sort and merge categories, reorder by dragging (not while filtered), batch AI rename, summarize, move and merge, expand and collapse, and export the doc list.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Document List
Each section row and category header has a ⋮ actions menu. Do the steps in order; they all use the same case.

### Organize Sections
- Rename a section: ⋮ → "Rename", type a new name ending in " QA", press Enter.
- CHECK the new name is shown in the doc list.
- Record that section's displayed page count, then move it: ⋮ → "Move To...", pick a different category.
- CHECK it disappears from its old category and appears in the new one with the same section page count.
- Record the other sections' page counts, then delete another section: ⋮ → "Delete", confirm.
- CHECK the section is gone and the remaining sections keep their page counts.

### Organize Categories
- Click "Add Category" in the doc list actions bar, name it "QA Category", press Enter.
- Collapse a section in another category, hover it, and drag it by its grip handle (vertical lines icon) into the "QA Category" drop zone.
- CHECK "QA Category" now contains that section.
- On "QA Category": ⋮ → "Delete", choose a category to move its section to, and confirm.
- CHECK "QA Category" is gone and its section is in the chosen category.
- Refresh the page.
- CHECK the renamed and moved sections, the deleted section and the deleted category look the same as before the refresh.

### Filter
- Type part of a section name into the "Filter" input at the top of the doc list.
- CHECK only sections whose names match are shown. Then clear the filter.

### Duplicates
- Pick two sections with similar page counts: the larger has at most twice the pages of the smaller (two 1-page sections are ideal). The app only treats same-named sections as duplicates when their sizes are close.
- Rename one of them to exactly the same name as the other, so there is a duplicate.
- Click the "Duplicates" button in the doc list actions bar.
- CHECK a "Duplicates" dialog lists a group containing both sections.
- In that group, select one section to delete, click "Delete 1 Duplicate" and confirm.
- CHECK that section disappears from the document list and the other one is kept.

### Rotate a Section
- On a section with at least 2 pages: ⋮ → "Rotate".
- CHECK a "Rotate All Pages" dialog names the section and offers "Left", "Flip" and "Right". Choose "Right" and click "Rotate".
- CHECK all of that section's page thumbnails turn 90° clockwise. Refresh the page. CHECK they are still rotated.

### Work with Several Pages
- Expand a section with at least 4 pages. Click its first page tile, then Ctrl+click (Cmd+click on a Mac) its second and third page tiles.
- CHECK a bar shows "3 selected" with "Extract", "Rotate" and "Delete".
- Click "Extract". CHECK an "Extract to New Document" dialog says it will create a document from 3 selected pages, with "Document Name" and "Category" fields.
- Enter "QA Extracted <6 random digits>", choose the source section's category under "Category" (it starts empty and is required), and click "Create Document".
- CHECK a new section with that name and 3 pages appears, and the source section has 3 fewer pages (Extract moves the pages; it does not copy them).
- In the new section, click one page tile and Ctrl+click a second one, then click "Delete" in the bar.
- CHECK a "Delete Pages" dialog asks to delete 2 pages. Click "Delete 2 Pages".
- CHECK the new section now has 1 page. Refresh the page. CHECK the new section (1 page) and the source section's reduced page count are unchanged.

### Category Definition (review only)
- On a category header: ⋮ → "Add Category" (if the category already has a definition the item is "Refine Category"; use that).
- CHECK a progress view appears ("Defining Category from N Documents" or "Refining …"), followed by a review dialog ("Review Category Definition" or "Confirm Updated Category Definition") showing an AI-drafted definition.
- Close the dialog without saving (Cancel or the X). Do not click Save or Update: category definitions are shared by the whole organization and affect how every case is classified.
- CHECK no "Category saved" or "Category updated" toast appeared.

### Split and Merge a Section
- On a section with at least 3 pages: ⋮ → "Split".
- CHECK a "Split Document" dialog asks for "the page after which the document will be split", with "First Document Name" and "Second Document Name".
- Split after page 1, keep the suggested names and click "Split".
- CHECK there are now two sections in the same category: one with 1 page and one with the rest, with the same total page count.
- On the 1-page section: ⋮ → "Merge". CHECK a "Merge Documents" dialog shows "First Document", "Second Document" and "Merged Document Name".
- Choose the other part as the second document and click "Merge". CHECK they are one section again with all the pages.

### Category Operations
- On a category: ⋮ → "Rename", append " QA" and press Enter. CHECK the new name is shown.
- On a category with at least 2 sections: ⋮ → "Sort by Name". CHECK its sections are in A–Z order. Refresh. CHECK the order is kept.
- On a category with 2 to 4 sections: ⋮ → "Merge All".
- CHECK a "Merge All Documents" dialog says how many documents it will merge, with a warning that it can't be undone. Click "Merge All".
- CHECK the category now has a single section whose page count is the sum of the merged ones.

### Reorder by Dragging
- Collapse all categories. Drag one category by its grip handle (vertical lines icon) above the category before it. CHECK the order changes, and is kept after a refresh.
- Expand a category with at least 2 collapsed sections. Drag a section by its grip handle one position down. CHECK the order changes, and is kept after a refresh.
- Expand a section with at least 3 pages. Drag its last page tile to the first position. CHECK the page order changes, and is kept after a refresh.

### Dragging Is Off While Filtering
- Type a filter that matches at least 2 sections. CHECK no grip handles are shown on the visible section rows, and dragging a section doesn't move it.
- Clear the filter. CHECK all sections and their grip handles are back.

### Work with Several Sections
- Ctrl+click (Cmd+click on a Mac) two section rows. CHECK both are highlighted and a toolbar shows "2 selected" with "Move", "AI Rename", "Merge", "Summarize" and "Delete".
- Click "AI Rename". CHECK a "Renaming 2 sections..." or "2 sections renamed" toast appears (it may be brief), or the two section names change.
- Select two sections again and click "Summarize". CHECK the Chat tab shows your message starting "Summarize each of these sections:" with both names, and an answer arrives.
- Select two sections in the same category and click "Move", pick a different category in "Move To..." and confirm. CHECK both are now in that category.
- With those two still in the same category, select both and click "Merge". CHECK they become one section with the combined pages (a "Merging Sections" progress dialog may show briefly).

### Expand and Collapse
- Click a category header. CHECK its sections are hidden; click it again and CHECK they are shown.
- Click a section to expand it. CHECK its page thumbnails appear with page numbers; click it again to collapse.

### Export the Doc List
Exports are delivered by email; don't check file contents.
- Click "Export" in the doc list actions, select one category's checkbox, and click "Export".
- CHECK an "Exporting Your Document" dialog appears saying to check your email, with a file name starting with "Doclist:" and ending in ".pdf".
        """,
    ),
    create_qa_test(
        test_name="test-doclist-section-ops",
        user_prompt=f"""
## Objective
Test all section operations in the document list including rename, move, split, merge, and delete.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Section Operations Testing

### Rename Section
- Click the section actions menu (three dots) and select "Rename"
- CHECK inline input appears with current name pre-filled
- Test scenarios:
  - Rename with valid name (letters, numbers, special characters)
  - Try empty name (should show validation error)
  - Cancel rename with Escape key
  - Confirm with Enter key
  - CHECK name updates across UI immediately (optimistic update)
  - {CHECK_PERSISTENCE}

### Move Section to Different Category
- Select "Move To..." from section actions menu
- CHECK dropdown shows all available categories
- Record the section's displayed page count, then move it to a different category
- CHECK section disappears from source category and appears in target category
- CHECK the moved section retains its displayed page count
- Test moving to the same category (should be no-op or prevented)
- CHECK section order in target category

### Split Section
- Find a section with 2+ pages
- Select "Split" from section actions
- CHECK split UI appears allowing you to choose split point
- Split section at various page positions (beginning, middle, end)
- CHECK:
  - Two sections created with correct page distribution
  - Page order preserved
  - Both sections appear in same category
  - Page thumbnails display correctly
- CHECK "Split" option is disabled for single-page sections

### Merge Sections
- Test merge via section actions menu:
  - Select "Merge" from a section's actions
  - Choose target section from dropdown
  - CHECK sections combine with pages in correct order
- Test merge via merge button between sections:
  - Hover between two adjacent sections
  - Click the merge (+) button that appears
  - CHECK a Merge dialog opens, pre-filled with the two sections
  - Cancel once: CHECK nothing is merged
  - Open it again and confirm
  - CHECK sections merge and the UI updates immediately after confirming (optimistic update)
- CHECK merged section name (should use first section's name)
- {CHECK_PAGE_COUNT_UPDATES} correctly
- Test merging sections from different categories (should move first)

### Delete Section
- Record the displayed page counts of the other sections
- Select "Delete" from section actions
- {CHECK_CONFIRMATION_DIALOG}
- Test:
  - Confirm deletion - section should disappear
  - Cancel deletion - section remains
  - CHECK remaining sections retain their displayed page counts
  - CHECK deletion persists after refresh
- CHECK "Delete" stays available for the only section left in the fallback category (an empty fallback category is allowed)
        """,
    ),
    create_qa_test(
        test_name="test-doclist-category-ops",
        user_prompt=f"""
## Objective
Test all category operations in the document list including rename, sort, merge all, delete, and create.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Category Operations Testing

### Rename Category
- Click category actions menu and select "Rename"
- CHECK inline input appears with current name
- Test scenarios:
  - Rename with valid name
  - Try empty name (should validate)
  - Special characters and Unicode
  - Very long names (test UI overflow)
  - Cancel with Escape, confirm with Enter
  - CHECK name updates across all instances

### Sort Sections in Category
- Test "Sort by Name":
  - Sort ascending (A-Z)
  - Sort descending (Z-A)
  - CHECK sections reorder alphabetically
  - {CHECK_ORDER_PERSISTS}
- Test "Sort by Date":
  - Sort ascending (oldest first)
  - Sort descending (newest first)
  - CHECK correct date-based ordering
  - {CHECK_ORDER_PERSISTS}

### Merge All Sections in Category
- Select "Merge All" from category actions
- CHECK confirmation dialog shows correct section count
- Confirm merge
- CHECK:
  - All sections combine into single section
  - Pages maintain correct order
  - Page count is sum of all sections
  - Merged section uses appropriate name
  - Category now has only one section

### Delete Category
- Select "Delete" from category actions
- CHECK dialog shows:
  - Category name
  - Section count
  - Dropdown to select target category for sections
- Test scenarios:
  - Move sections to different category and delete
  - Cancel deletion
  - CHECK sections move correctly
  - CHECK category disappears
  - CHECK you cannot delete the last remaining category

### Create New Category
- Click "Add Category" button in doc list actions bar
- CHECK:
  - New category appears with placeholder name
  - Auto-assigned color (unique from existing)
  - Inline input is active for naming
  - Can drag sections into new empty category
  - Can cancel creation (Escape key)
  - Category saves with Enter key
  - Appears in correct order
        """,
    ),
    create_qa_test(
        test_name="test-doclist-drag-drop",
        user_prompt=f"""
## Objective
Test all drag and drop functionality in the document list including reordering categories, sections, and pages.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Drag & Drop Testing
Rules in the current app: categories and sections can only be dragged while they are **collapsed** (the grip handle appears on hover), and sections can only be dropped into an **expanded** category. Dragging is off in export mode and multi-select mode.

### Reorder Categories
- Collapse a category, hover it, and drag it by the grip handle (vertical lines icon)
- CHECK an expanded category shows no grip handle and can't be dragged
- Test:
  - Move a category up, down, to the first and to the last position
  - Drop on an invalid area: CHECK it snaps back
  - CHECK visual feedback during drag
  - {CHECK_ORDER_PERSISTS}

### Reorder Sections Within Category
- With the category expanded and the section collapsed, drag a section within the category
- CHECK an expanded section (pages showing) can't be dragged
- Test:
  - Move a section up and down, and drop it between other sections
  - CHECK a blue insertion line shows where the section will land (other sections don't move out of the way)
  - CHECK section order updates immediately
  - {CHECK_ORDER_PERSISTS}

### Move Sections Between Categories
- Expand the target category, then drag a collapsed section into it
- CHECK:
  - The section appears in the new category with its pages and page-count badge unchanged
  - Moving out the last section of a category removes that (now empty) category
- Create a new category with "Add category", then drag a section into its dashed drop zone ("Category created, drag sections or pages here to activate it."): CHECK the category becomes a normal category with that section
- Do several moves one after another: CHECK the final state is correct and no "Outdated Version Detected" dialog appears
- {CHECK_ORDER_PERSISTS}

### Reorder Pages Within Section
- Expand a section to show page thumbnails
- Drag individual pages to reorder
- Test:
  - Reorder pages within the section
  - Move the first page to the last position, and the last page to the first
  - CHECK a blue line shows where the page will land
  - CHECK page numbers update correctly
  - CHECK thumbnails display in the correct order
  - {CHECK_ORDER_PERSISTS}

### Drag & Drop Edge Cases
- Test with slow internet (enable throttling): CHECK the order updates immediately and is still correct once the request finishes
- With throttling on, drop a section and immediately try to drag another section, category or page:
  - CHECK dragging is disabled (no grip handle, nothing moves) while the first move is still saving
  - CHECK dragging works again as soon as the save finishes, and the second move then applies
  - CHECK no "Outdated Version Detected" dialog appears (version conflicts are only for edits by another user)
- If a page move fails, CHECK it reverts and the toast "Failed to move the page. Please try again." appears (you may not be able to force a failure; skip if so)
        """,
    ),
    create_qa_test(
        test_name="test-doclist-batch-ops",
        user_prompt=f"""
## Objective
Test batch operations and multi-select functionality in the document list.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Batch Operations & Multi-Select Testing
Batch selection uses **Shift+click and Cmd/Ctrl+click on section rows** (outside export mode). The checkboxes only appear in export mode and are not used for batch actions.

### Multi-Select Sections
- Test selection methods:
  - Cmd/Ctrl+click section rows to select non-contiguous sections
  - Shift+click to select a range of sections
- CHECK:
  - Selected sections have a highlighted (blue) background
  - Once 2 or more sections are selected, a toolbar appears showing "N selected" with Move, AI Rename, Merge, Summarize and Delete
  - Cmd/Ctrl+click a selected section to deselect it
  - The toolbar's close (X) button clears the selection

### Merge Multiple Selected Sections
- Select 2+ sections (same or different categories)
- Click "Merge" in the selection toolbar
- CHECK:
  - The merge starts immediately (there is no confirmation dialog) and a "Merging Sections" / "Please wait..." dialog is shown
  - The result keeps the name and category of the first selected section in list order
  - All pages are combined in the correct order
  - {CHECK_SELECTION_CLEARS} merge
  - {CHECK_PAGE_COUNT_UPDATES} correctly

### Move Multiple Selected Sections
#### Move to an Existing Category in Document-List Order
- Clear any search filter, exit export mode, and clear section selection.
- Find three sections in one source category and record their names, displayed page counts and top-to-bottom order as A1, A2, A3. These are labels for this test, not required section names. If needed, split a multi-page section to prepare three sections before continuing.
- Choose a different, already saved target category containing at least one section. Record its current section order and the displayed page counts of the unselected sections in both categories.
- Hold Ctrl (Cmd on macOS) and click the section row A3 FIRST, then A1. Do not use export checkboxes or Shift-click: click order must be opposite to document-list order.
- CHECK exactly A1 and A3 are selected, A2 is not selected, and the section selection toolbar shows a count of 2.
- Click "Move" in the section selection toolbar, choose the saved target category in "Move To...", then confirm with "Move".
- CHECK:
  - The target's original sections remain in the recorded order, followed by A1 then A3, NOT A3 then A1.
  - A1 and A3 disappear from the source; A2 stays in the source and unselected sections keep their order.
  - A1 and A3 retain their recorded section page counts; unselected sections' page counts are unchanged.
  - {CHECK_SELECTION_CLEARS} move.
- Refresh the page and reopen the categories.
- {CHECK_ORDER_PERSISTS}: the target still ends with A1, A3, and neither moved section reappears in the source.

#### Move to a New Category in Document-List Order
- Use "Add Category" to create a uniquely named empty category in the document list. If a create-new-name option is offered, select it. Do not refresh or move any documents into it yet: this must still be a new, unsaved category, not an existing saved category.
- Choose two sections from DIFFERENT source categories. Record their names and current top-to-bottom order across the whole document list as U then V, and record their displayed section page counts and those of the unselected sections in their source categories.
- Clear section selection, then Ctrl/Cmd-click V FIRST and U SECOND.
- CHECK exactly U and V are selected and the section selection toolbar shows a count of 2.
- Click "Move" in the section selection toolbar, choose the newly added empty category in "Move To...", then confirm with "Move".
- CHECK:
  - The new category contains exactly U then V, NOT V then U.
  - U and V disappear from their respective source categories; unselected sections keep their order.
  - U and V retain their recorded section page counts; unselected sections' page counts are unchanged.
  - {CHECK_SELECTION_CLEARS} move.
- Refresh the page and reopen the categories.
- {CHECK_ORDER_PERSISTS}: the new category remains saved with exactly U then V, and neither section reappears in its source category.

### Delete Multiple Selected Sections
- Select multiple sections
- Click "Delete" in the selection toolbar
- CHECK:
  - A "Delete Sections" confirmation dialog lists the selected section names
  - Cancel keeps all sections
  - On confirm, all selected sections are deleted
  - {CHECK_SELECTION_CLEARS} deletion
- Deleting every section of a category is allowed
        """,
    ),
    create_qa_test(
        test_name="test-doclist-export",
        user_prompt=f"""
## Objective
Test export functionality in the document list including PDF export and table of contents.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Export Functionality Testing
Exports are generated on the server and **delivered by email**; nothing downloads in the browser, so don't check file contents.

### Enter Export Mode
- Click the "Export" button in the doc list actions
- CHECK:
  - Checkboxes appear for categories and sections, plus a select-all checkbox
  - The header shows the Filter input, "Cancel", and an "Export" button with a ▾ menu
  - The ▾ menu lists "Export Full Doc List as PDF", "Export Table of Contents as PDF", "Export Full Doc List as DOCX" and "Export Table of Contents as DOCX"
  - Section/category action menus are hidden and drag & drop is disabled

### Select Sections for Export
- Test selection in export mode:
  - Select individual sections, an entire category, all sections, and a mix from different categories
  - CHECK "Selected: N" shows the number of selected **sections**
  - CHECK the select-all checkbox shows a partial state when only some sections are selected
- With nothing selected: CHECK the Export button is disabled

### Exit Export Mode
- With some sections selected, click "Cancel"
- CHECK a "Discard Selection" dialog appears; "Keep" stays in export mode with the selection, discarding leaves export mode
- With nothing selected, "Cancel" leaves export mode directly
- CHECK "Cancel" is enabled in export mode before any export is started

### Export Full Doc List as PDF
- Select sections and click "Export" (defaults to the full doc list as PDF)
- CHECK:
  - The button shows a spinner and "Exporting..." and can't be clicked again
  - While "Exporting..." is shown, "Cancel" is disabled (the export can't be cancelled once requested). This only lasts a second or two, so take a screenshot right after clicking Export
  - An "Exporting Your Document" dialog appears saying "Check your email" and showing the file name (starting with "Doclist:" and ending in ".pdf")
  - Export mode exits and the Export button briefly shows a check mark

### Export Table of Contents
- Enter export mode again, select sections, and choose "Export Table of Contents as PDF" from the ▾ menu
- CHECK the dialog shows a file name starting with "TOC - " and ending in ".pdf"

### Export Edge Cases
- Select a large number of sections (or all) and export: CHECK it starts normally
- Click Export repeatedly: CHECK only one export starts (the button is disabled while exporting)
        """,
    ),
    create_qa_test(
        test_name="test-doclist-search",
        user_prompt=f"""
## Objective
Test filter and search functionality in the document list.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Filter & Search Testing
The "Filter" input at the top of the doc list filters sections by **section name only** (page text is not searched).

### Basic Filtering
- Type part of a section name into the Filter input
- CHECK:
  - Only sections whose name matches are shown; non-matching sections are hidden
  - Matching is case-insensitive
  - Categories that contain matches are expanded automatically
  - Category headers without matches stay visible but show no sections
- Type a word that appears only in a page's text, not in any section name: CHECK no sections match
- Clear the input (or click its X): CHECK all sections are shown again and categories return to their default expanded/collapsed state

### Fuzzy Matching
- Type a section name with some letters left out but in order (e.g. "mdcl rcrd" for "Medical Record")
- CHECK the section still matches
- Matching letters are skipped-letter tolerant, not typo tolerant: a misspelled or transposed name may not match, which is expected

### Highlighting and Order
- Enter a search term
- CHECK:
  - The matched characters in each section name are shown in **bold**
  - For a multi-word query, each word's match is bold
  - Results within a category are ordered by match quality (best match first)
  - Bold highlighting disappears when the search is cleared

### Search Edge Cases
- Search while categories are collapsed: CHECK matching categories expand
- Search in export mode: CHECK the filter still works
- Type and clear the search several times quickly: CHECK the list stays consistent
- Search with special characters such as ( ) [ ] * ?: CHECK nothing breaks
        """,
    ),
    create_qa_test(
        test_name="test-doclist-no-section-drag-while-filtered",
        user_prompt=f"""
## Objective
Check that sections can't be dragged while the document list filter has text (filtered results are
ordered by match quality, not saved order), and that dragging works again once the filter is cleared.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Section Drag While Filtered

### Baseline (no filter)
- Make sure the filter input at the top of the doc list is empty and all sections are collapsed.
- Note the order of the sections in a category that has at least 3 sections.
- CHECK the grip handle (vertical lines icon) is shown on collapsed section rows.

### Filter active
- Type a term in the filter that matches at least 2 sections (e.g. part of a section name that occurs more than once).
- CHECK only matching sections are shown.
- CHECK no grip handle is shown on any visible section row.
- Try to drag a visible section (press and drag on the row, and on where the grip normally is) below another visible section.
- CHECK the section doesn't move and no drop zone indicator appears.
- Refresh the page and clear the filter.
- CHECK the section order is the same as the order noted in the baseline (nothing was saved).

### Filter cleared
- Type a term in the filter again, then clear it completely.
- CHECK all sections are shown again and the grip handles are back on collapsed section rows.
- Drag a section one position down within its category.
- CHECK the section moves to the dropped position.
- {CHECK_ORDER_PERSISTS}
        """,
    ),
    create_qa_test(
        test_name="test-doclist-duplicates",
        user_prompt=f"""
## Objective
Test duplicate detection functionality in the document list.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Duplicate Detection Testing

### Find Duplicates
- If there is no "Duplicates" button or no duplicate groups, create a duplicate first: rename one section to exactly the same name as another section.
- Click the "Duplicates" button
- CHECK:
  - A dialog titled "Duplicates" opens, with no red error message under the title (its description is screen-reader-only, so don't check for visible description text)
  - Duplicate groups are listed, each labelled "Identical" or "Possible match" with a page count (there is no similarity percentage)
  - Selecting a group shows its sections side by side for comparison
  - "Sync scroll" scrolls the compared sections together

### Rename from the Duplicates dialog
- In the side-by-side view, use "Rename" on one section and enter a new name
- CHECK the new name shows in the dialog and in the document list

### Delete Duplicates
- In the side-by-side view, select every section in the group
- CHECK the message "At least one section must be kept" appears and the delete button is disabled
- Unselect sections until one is selected for deletion
- CHECK the button reads "Delete 1 Duplicate" and "1 section to delete" is shown
- Click the delete button: CHECK a confirmation dialog shows which sections will be deleted and which are kept
- Cancel once: CHECK nothing is deleted
- Delete again and confirm
- CHECK the deleted section disappears from the document list and the duplicates list updates (the group disappears if only one section is left)

### Analyze with AI
- Click "Analyze with AI"
- CHECK progress is shown while analyzing, then either groups labelled "AI Detected" appear or a notification "AI analysis complete" with "No new duplicate groups found." appears (it disappears after a few seconds, so watch for it as soon as analysis ends)
        """,
    ),
    create_qa_test(
        test_name="test-doclist-expand-collapse",
        user_prompt=f"""
## Objective
Test expand and collapse functionality in the document list.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Expand/Collapse Testing

### Category Accordion
- Click category header to expand/collapse
- Test:
  - Single category expand/collapse
  - Expand all / collapse all
  - Auto-expansion behavior (small lists auto-expand)
  - State persists during session
  - Drag into collapsed category auto-expands

### Section Page Thumbnails
- Click section to expand page thumbnails
- Test:
  - Thumbnails load correctly
  - Can scroll through many pages
  - Lazy loading behavior
  - Thumbnail quality
  - Page numbers display correctly
        """,
    ),
    create_qa_test(
        test_name="test-chat",
        user_prompt=f"""
## Objective
Test the main chat flow: ask a question about the case, get an answer with sources, open a source, and clear the chat.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Chat Testing

### Ask a Question
- Click the Chat tab in the right panel.
- Type "What injuries did the patient have?" and press Enter.
- CHECK your message appears and a loading indicator shows while the answer is generated.
- Wait for the answer.
- CHECK the answer is about the John Doe case and contains inline source citations (small reference chips).

### Open a Source
- Click one of the citations (if several are grouped behind a "Show N sources" button, open it and click one).
- CHECK the document viewer jumps to the cited page and highlights the cited text.

### Copy and Export
- Hover the answer and click its "Copy" button. CHECK the button briefly changes to "Copied".
- Click "Export" in the chat's bottom toolbar. CHECK an "Export Chat" dialog opens with an "Export as" format select and an "Include Sources" option.
- Keep the default format, turn "Include Sources" on and click "Export". CHECK an "Export Started" message says the file will be emailed. (Exports are delivered by email; don't check the mailbox or downloads.)

### New Chat and History
- Open the conversation selector at the top of the Chat tab (it shows the current chat's title or "Select a conversation") and choose "New Chat".
- CHECK the empty chat state ("Ask SKY anything") is shown.
- Ask "What treatments did the patient receive?" and wait for the answer. CHECK it answers about treatments.
- Open the conversation selector again. CHECK the "Chat Sessions" list shows both chats, each with a message count (e.g. "2 msgs").
- Select the first chat. CHECK its messages (the injuries question and answer) are shown again.

### Prompt Tips
- Choose "New Chat" in the conversation selector. CHECK the empty state shows "Ask SKY anything", a tip card with a dashed border (a label such as "BE SPECIFIC", a ✕ example and a ✓ example), and suggested questions below it.
- Click the tip card. CHECK its ✓ example is sent as your message and an answer arrives.

### Image Attachment
- On your machine, create a PNG named "qa-image.png" (e.g. with Python PIL: a 400×200 white image with the black text "QA IMAGE <6 random digits>").
- Click the "+" button ("Add files") next to the chat input, then "Add Photos", and choose qa-image.png.
- CHECK a thumbnail with a "Remove image" button appears above the input.
- Type "What text is written in the attached image?" and send it.
- CHECK your message shows the image, and the answer contains "QA IMAGE" and your digits.

### Share the Chat
- If a "Share" button is shown above the chat (next to a "Private" badge): click it.
  - CHECK a "Share Conversation" dialog with the checkbox "Share this conversation with my organization". Tick it and click "Share Chat".
  - CHECK the badge now says "Shared" and the button reads "Manage". Click "Manage", then "Stop Sharing". CHECK the badge says "Private" again.
- If there is no "Share" button, record this CHECK as failed with "chat sharing not enabled for this organization".

### Clear
- Click the Clear button.
- CHECK the messages are gone and the empty chat state ("Ask SKY anything") is shown.
        """,
    ),
    create_qa_test(
        test_name="test-case-workspace",
        user_prompt=f"""
## Objective
Test the main case workspace flows besides the doc list and chat: the PDF viewer (select a page, zoom, OCR text, rotate, delete a page, go to a page, highlight text, crop, sticky notes), the Summary tab (rewrite, format, export) and Notes tab (export), and sharing the case.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## PDF Viewer Testing
From here to the end of the test, this overrides the "abort" rule above: if a CHECK fails, record it and continue with the next step. Only abort if the app is unusable.

### Select a Page
- Expand a section in the doc list and click one of its page tiles.
- CHECK the page opens in the viewer, its tile is highlighted in the doc list, and a bottom toolbar reads "Page N selected".

### Zoom
- Click Zoom in the bottom toolbar and hover the page.
- CHECK the page is shown enlarged and readable. Click Zoom again to turn it off.

### Text (OCR View)
- Click Text in the bottom toolbar.
- CHECK a dialog shows the page's recognized text next to the PDF page, and the text matches the page. Close it.

### Rotate Page
- Click Rotate in the bottom toolbar.
- CHECK the page and its doc list thumbnail rotate.
- {CHECK_PERSISTENCE}

### Delete Page
- Select a page and click Delete in the bottom toolbar, then confirm.
- CHECK the page is removed from the viewer and the doc list, and the section's page count drops by one.
- {CHECK_PERSISTENCE}

### Go to a Page
- In the page number box ("Current page", shown as "<page> / <total>"), type 2 and press Enter.
- CHECK the viewer shows page 2 of the document and the box reads 2.

### Highlight (Text Snip)
- Select a page that has printed text and work on that page only (Highlight only works on the selected page). Click "Highlight" in the bottom toolbar.
- Draw a closed loop around one whole line of text: press a little above and to the left of the line, drag right along the top, down past the bottom of the line, back left along the bottom, and release near where you started. The loop must be at least 30 px tall and 30 px wide on screen. The app ignores anything smaller, including a flat stroke along the line, without any message.
- If no toast appears, use the rectangle mode instead: click once above and to the left of the line, then click once below and to the right of it (corners at least 30 px apart vertically and horizontally).
- CHECK the text from that line was copied. Either is enough:
  - a "Text copied" toast with "Copied: …" (it disappears after a few seconds, so look right after releasing), or
  - the clipboard holds words from that line: click the browser's address bar, press Ctrl+V (Cmd+V on a Mac), read what was pasted, then press Escape to discard it. Don't paste into any field in the app.
- Click "Highlight" again to turn it off.

### Crop to Copy
- Click "Crop to Copy" in the bottom toolbar, drag a rectangle over part of the page and release.
- CHECK an "Image copied" toast appears (or "Image ready" with a "Download" button if the clipboard is not available).
- Click "Crop to Copy" again to turn it off.

### Sticky Note
- Click "Add Note" in the bottom toolbar, then click an empty area of the page.
- CHECK a note opens titled "Annotation - Page N" with a "Type a note..." field.
- Type "QA sticky <6 random digits>" and click "Save and Close".
- CHECK a note marker is shown on the page where you clicked.
- Open the "Notes" tab in the right panel. CHECK a "Page Notes" list shows your note text.
- Refresh the page. CHECK the marker is still on the page and the note is still in "Page Notes".
- Click the note in "Page Notes" (or its marker on the page) to open it, then click the trash icon ("Delete Note").
- CHECK the marker is gone from the page and the note is no longer in "Page Notes".

## Summary Tab
- Click a section in the doc list, then open the "Summary" tab in the right panel.
- CHECK after a few seconds a summary appears under the section's name (in capitals) and it describes that section's document.
- Click a page tile of that section.
- CHECK the title changes to "<SECTION NAME> – PAGE <N>" and the summary changes to that page.
- Look for a word with a dotted yellow underline in the summary (a defined term, e.g. a medication or medical term). Click it.
- CHECK a dialog titled with that term shows its definition, with "Copy" and "Close". Click "Close".
- Click the section again (so the section summary is shown). Hover the summary text and click "Rewrite" in the row that appears under it.
- CHECK a spinner shows on "Rewrite", then a summary is shown again (not empty, no error message).
- Hover the summary again and click "Format". Type "Rewrite as a bullet list" in "Formatting instructions (optional)" and click "Apply".
- CHECK after it finishes the summary is shown as a bulleted list (no error message).
- Click "Export" in the Summary tab's bottom toolbar and choose "Export as PDF".
- CHECK an "Export Started" message says the file will be emailed. (Exports are delivered by email; don't check the mailbox or downloads.)

## Notes Tab
- Open the "Notes" tab and type "QA note <6 random digits>" in the editor.
- Wait 5 seconds.
- CHECK the status under the editor reads "Edited just now by …" (it may briefly show "Saving...").
- Refresh the page and open the Notes tab again.
- CHECK your note text is still there.
- Click "Export" in the Notes tab's bottom toolbar and choose "Export as DOCX".
- CHECK an "Export Started" message says the file will be emailed. (Exports are delivered by email; don't check the mailbox or downloads.)

## Share the Case
Do this part last: it logs you out.

{INBOX_INSTRUCTIONS}
- Click "Share" in the doc list header.
- CHECK a "Guest Access" dialog opens.
- Enter "qa+guest-<6 random digits>@{{inbox_domain}}" as GUEST_EMAIL and click "Create Link".
- CHECK a card with GUEST_EMAIL and a share link (with a "Copy" button) appears. Copy the link and note it as SHARE_LINK.

### Guest Login
- Log out (avatar in the top-right corner → "Log Out").
- Open SHARE_LINK.
- CHECK a "Check Your Email" page says a code was sent to GUEST_EMAIL.
- Read the newest email to GUEST_EMAIL from the QA inbox. CHECK it arrives within 2 minutes and contains a 6-digit code.
- Enter the code. CHECK you land in the shared case (its name is shown) and can open a document in the viewer.
- CHECK owner-only actions are not available to the guest: no "Share" button and no way to upload files.
- Log out, then log in again as the QA user (see the login instructions above) and open the case.

### Revoke Access
- Click "Share", then the trash icon ("Revoke Access") on GUEST_EMAIL.
- CHECK the guest is removed from the dialog.
- Log out and open SHARE_LINK again. CHECK a page says "This link is no longer available".
        """,
        # Logs out (Share the Case): own account, see SHARED_ACCOUNT.
        account="logout-workspace",
    ),
    create_qa_test(
        test_name="test-chronology",
        user_prompt=f"""
## Objective
Test the main Chronology flows: see the case's events, open a source, edit, confirm and reset an event, add an event from the PDF viewer, delete it, and export the chronology.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Chronology Testing
The event list only renders rows that are on screen. To work with a specific event, type a distinctive word from it into the "Filter" box above the list instead of scrolling. Each row's ⋮ "Actions" button only appears while you hover the row.

### Events
- Open the "Chronology" tab in the right panel.
- If a "Case Chronology" view with a "Generate" button is shown, click "Generate" and wait until the grey placeholder rows turn into events (up to 5 minutes, checking every 30 seconds).
- CHECK the tab lists events, each with a date (undated ones are grouped under "Undated") and a page source badge.
- Click the source badge of one event.
- CHECK the document viewer opens that page.

### Edit and Confirm an Event
- Pick an event and filter the list to it. Hover it, click ⋮ "Actions" → "Edit".
- CHECK an "Edit Event" dialog opens with the event's Detail filled in.
- Add " QA edit" at the end of Detail and click "Save".
- CHECK the row shows the new detail and an "Edited" badge.
- Refresh the page, open the Chronology tab and filter to "QA edit" again.
- CHECK the edit is still there.
- Clear the filter, pick a different event that has no review badge, hover it and click ⋮ "Actions" → "Confirm".
- CHECK that event now shows a "Confirmed" badge.

### Add an Event from the Viewer
- Select a page in the document viewer and click "Add to Chronology" in the bottom toolbar.
- CHECK an "Add Event" dialog opens. Wait until "Pre-filling fields with AI…" is gone.
- Set Detail to "QA added event", fill in a Date if it is empty, and click "Create".
- CHECK the right panel switches to the Chronology tab and, after filtering to "QA added event", the event is listed with a "Manual" badge.

### Reset an Edited Event
- Before resetting, note a distinctive word from the original Detail of the event you edited (the text before " QA edit").
- Filter to "QA edit". Hover the event and click ⋮ "Actions" → "Reset to Extracted" (it applies right away, no dialog).
- CHECK the event no longer matches the "QA edit" filter.
- Filter by the distinctive word you noted. CHECK the event is listed with its original detail and no "Edited" badge.

### Delete an Event
- Filter to "QA added event". Hover the event and click ⋮ "Actions" → "Delete".
- CHECK a "Delete Event" confirmation dialog opens. Click "Delete".
- CHECK the event is gone: filtering to "QA added event" shows no events.
- Refresh the page, open the Chronology tab and filter to "QA added event" again. CHECK it is still gone.

### Export
- Clear the filter. Click "Export" in the Chronology tab's toolbar and choose "Export as DOCX".
- CHECK an "Export Started" message says the file will be emailed. (Exports are delivered by email; don't check the mailbox or downloads.)

### Reorder Events
- With no filter, find two neighbouring events in the dated list. Drag the upper one by its timeline dot (the "Reorder event" handle) below the other.
- CHECK the two events swap places. (The new order isn't saved, so don't check it after a refresh.)

### Duplicates
- Pick a dated event and note its Date and Detail exactly.
- Click "Event" ("Add event") in the Chronology toolbar. Enter the same Date and exactly the same Detail, fill any other required fields, and create it (click "Continue" and then "Create" if the dialog has two steps).
- CHECK both events now show a small coloured dot ("Review 1 possible duplicate" on hover).
- Click the dot. CHECK a "Possible Duplicates" dialog shows a group marked "Exact Match" with "2 events".
- Click "Delete" on the event you just added and confirm "Delete" in the "Delete Event" dialog.
- CHECK the group is gone (the dialog may close by itself) and the original event is still listed.
        """,
    ),
    create_qa_test(
        test_name="test-version-management",
        user_prompt=f"""
## Objective
Test the main version flows: clone a version, switch between versions, and delete a version.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Version Management Testing

The versions dropdown and the ⋮ actions button are on the case's files page.

### Create a Version
- Wait until all files in the case have finished processing (creating a version is disabled until then).
- Click the ⋮ button next to the version select, choose "Create Version", enter a new version name and confirm.
- CHECK a "Version ready" message appears, the app switches to the new version, and it has the same documents as Master.

### Switch Between Versions
- Open the versions dropdown and select Master, then the new version again.
- CHECK the documents and doc list update to the selected version each time.

### Archive a Document and Add It Back
- On the new version, open one file's ⋮ actions menu and choose "Archive".
- CHECK an "Archive Document" dialog names the file. Click "Archive".
- CHECK the file is gone from the new version's file list. Note its name as ARCHIVED_FILE.
- Switch to Master. CHECK ARCHIVED_FILE is still listed there.
- Select ARCHIVED_FILE's checkbox and click "Add to Version". In the dialog choose the new version under "Select version" and click "Send Files".
- CHECK "Adding to Version..." is shown, then "Version ready", and the app switches to the new version with ARCHIVED_FILE listed again.

### Delete Version
- On the new version, click ⋮ next to the version dropdown, choose Delete, and confirm.
- CHECK the version disappears from the dropdown and the app switches back to Master.

### Edit the Case
- Click the ⋮ ("More actions") button next to the case title and choose "Edit".
- CHECK an "Edit Case" dialog opens with the case name filled in.
- Append " QA" to the case name and save (click "Continue" if shown, then "Edit" or "Save").
- CHECK the case title now ends with " QA". Refresh the page. CHECK it still does.
        """,
    ),
    create_qa_test(
        test_name="test-custom-reports",
        user_prompt=f"""
## Objective
Test the main custom report flow end to end: create a report template in Settings, generate a report from it on a case, work with the report (sources, edit, section rewrite, format, AI Editor), make it outdated by changing the doc list and rewrite it, export it, then edit, duplicate, export and re-import the template, and delete the templates.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

---

## Rules for this test
- Report templates are shared by the whole organization and other QA sessions may run at the same time. Pick a unique template name now: "QA Report " followed by 6 random digits (e.g. "QA Report 482913"), and use it everywhere below as TEMPLATE_NAME.
- Only touch the template you created. Do not set any template as default, and do not edit or delete other templates.
- Report generation takes a few minutes. When a step says to wait for the report, wait up to 10 minutes, checking every 30 seconds.
- Cleanup: at the end, even if a CHECK failed or you aborted, delete every template whose name starts with TEMPLATE_NAME (TEMPLATE_NAME itself, "TEMPLATE_NAME Copy" and "TEMPLATE_NAME Imported", whichever exist; see "Delete the Template"). If deleting fails, mention it in the summary.

## Create a Report Template
- Open Settings and click "Reports" in the settings menu (URL ends with /settings/reports).
- Click "+ Template". CHECK a "Create Report Template" dialog opens at "Step 1 of 2".
- Click "Continue" with the fields empty. CHECK the validation message "The name field can't be empty" appears and you stay on step 1.
- Fill in:
  - Template name: TEMPLATE_NAME
  - Definition: "QA test template with two short sections"
- Click "Continue". CHECK step 2 shows one empty section.
- Fill in the first section:
  - Title: "Case Overview"
  - Purpose: "Summarize the case"
  - Prompt (click "Click to add prompt" to open it): "In 3 to 5 sentences, summarize who the patient is, what happened, and the main injuries. Cite the source pages."
- Click "+ Section" and fill in the second section:
  - Title: "Treatment Summary"
  - Purpose: "Summarize the treatment"
  - Prompt: "List the main treatments and providers as a short bullet list. Cite the source pages."
- Click "Save".
- CHECK:
  - The dialog closes
  - A card named TEMPLATE_NAME appears in the template list with a "New" badge
- Using the External API with the bearer token from {{api_key_secret}}: `GET /reports/templates`. CHECK the response includes a template named TEMPLATE_NAME.

## Generate a Report
- Go back to the case and click "Launch Sky".
- Open the "Reports" tab in the right panel.
- Open the report selector: the combobox at the top of the panel. It may say "Choose a Report or Template" or show another report's name. If a "Generated Reports" card list is shown, use the selector above it.
- Type "QA Report" in "Search templates" and select TEMPLATE_NAME.
- CHECK a "Generate Report" view appears with TEMPLATE_NAME as its title and a "Generate" button.
- Click "Generate".
- CHECK generation progress is shown (e.g. "Preparing your report" and/or "N of 2 sections ready" in the panel, or a "Generating 1 report" widget in the bottom-right corner).
- Wait for the report to finish.
- CHECK:
  - The report shows two sections titled "Case Overview" and "Treatment Summary"
  - Both sections have generated text about the John Doe case (not empty, no "Failed to generate this section" error)
  - The text contains inline source citations (small reference chips)
- Using the External API: `GET /cases/{{{{caseId}}}}/reports`. CHECK it includes a report for TEMPLATE_NAME.

## Sources
- In "Case Overview", click one inline source citation (if several are grouped behind a "Show N sources" button, open it and click one).
- CHECK the document viewer jumps to the cited document page.

## Edit a Section
- Hover over "Case Overview" and click "Edit" (pencil icon) in the action bar.
- CHECK the section turns into an inline editor (no modal) with "Cancel" and "Save Changes" buttons.
- Add the sentence "QA edit marker." at the end of the section text and click "Save Changes".
- CHECK the editor closes and the section shows "QA edit marker.".
- Refresh the page and open TEMPLATE_NAME's report in the Reports tab again (via the selector or the "Generated Reports" cards). CHECK "QA edit marker." is still there.

## Rewrite a Section
- Hover over "Treatment Summary" and click "Rewrite".
- CHECK the panel shows that the section is being rewritten (e.g. "Rewriting “Treatment Summary”").
- Wait until it finishes.
- CHECK:
  - "Treatment Summary" shows regenerated text (not empty, no error)
  - "Case Overview" still contains "QA edit marker." (other sections are unchanged)

## Format a Section
- Hover over "Treatment Summary" and click "Format". Type "Use a numbered list" in "Formatting instructions (optional)" and click "Apply".
- CHECK after it finishes "Treatment Summary" is shown as a numbered list (no error message).

## AI Editor
- Click "✦ AI Editor" at the bottom of the report panel. If there is no such button, record this CHECK as failed with "AI Editor not available for this organization" and continue with the next part.
- CHECK the AI Editor opens with the "Tell AI what to change in the report…" box.
- Type "In Case Overview, add the sentence QA AI edit. at the end" and send it.
- CHECK progress steps appear (e.g. "Working on it…", "Drafting…"), then a plan starting "Here's what I'm changing:".
- CHECK "Case Overview" shows a "Suggested edit" with "Accept" and "Reject".
- Click "Accept". CHECK "Case Overview" now contains "QA AI edit." and still contains "QA edit marker.".
- Close the AI Editor.

## Outdated Report after a Doc List Change
- In the doc list on the left, move any section to a different category (section ⋮ menu → "Move To...").
- Go back to the Reports tab with TEMPLATE_NAME open.
- CHECK:
  - A "Documents changed" banner with a "Rewrite" button appears
  - The section-level "Rewrite" button is disabled while the report is outdated
- Click "Rewrite" in the banner and wait for the report to finish.
- CHECK:
  - The "Documents changed" banner is gone
  - Both sections have generated text again

## Export
- Click "Export" at the bottom of the report panel.
- CHECK an "Export Report" dialog opens with an "Export as" format select (DOCX selected by default) and a checked "Show References" option.
- Keep DOCX and click "Export".
- CHECK an "Exporting Your Document" dialog appears, saying to check your email, with a file name ending in ".docx". Close it.
  (The file is delivered by email; don't check the mailbox.)

## Generate Again
- In the Reports tab, open the report selector at the top. On TEMPLATE_NAME's row, hover the round status icon (a green check) until it turns into a refresh icon, and click it.
- CHECK a "Generate Again" dialog asks "Are you sure you want to regenerate the TEMPLATE_NAME report? This will replace the current version." Click "Regenerate".
- CHECK the report shows generation progress, and within 10 minutes both sections have newly generated text without "QA AI edit." (the old version was replaced).

## Manage the Template
Go to Settings → Reports and find the TEMPLATE_NAME card. Each card has a ⋮ menu ("More actions").

### Edit
- ⋮ → "Edit Manually". CHECK an "Edit Report Template" dialog opens at "Step 1 of 2" with TEMPLATE_NAME and its definition filled in.
- Add " (edited)" at the end of Definition and click "Continue". CHECK step 2 shows the "Case Overview" and "Treatment Summary" sections.
- Change the title "Treatment Summary" to "Treatment Overview" and click "Save". CHECK the dialog closes.
- Open ⋮ → "Edit Manually" again. CHECK the definition ends with " (edited)", and after "Continue" the second section is titled "Treatment Overview". Click "Cancel".

### Duplicate
- ⋮ → "Duplicate". CHECK a card named "TEMPLATE_NAME Copy" appears.
- On "TEMPLATE_NAME Copy": ⋮ → "Delete", confirm. CHECK that card is gone and TEMPLATE_NAME is still listed.

### Export and Import JSON
- On TEMPLATE_NAME: ⋮ → "Export". CHECK a "Template exported" toast appears and a .json file is downloaded (spaces in the name become "_", e.g. "QA_Report_482913.json").
- Open the file. CHECK it has "name": TEMPLATE_NAME, the edited definition, and two sections titled "Case Overview" and "Treatment Overview".
- Click "Import" at the top of the template list → "Import from JSON" and choose that file.
- CHECK a "Template already exists" toast appears and no new card is added.
- Copy the file to "qa-import.json" and change its "name" value to "TEMPLATE_NAME Imported" (keep everything else). Import "qa-import.json" the same way.
- CHECK a card named "TEMPLATE_NAME Imported" appears.
- On "TEMPLATE_NAME Imported": ⋮ → "Delete", confirm. CHECK that card is gone.

## Delete the Template
- Go to Settings → Reports and find the TEMPLATE_NAME card.
- Open its ⋮ menu ("More actions") and click "Delete".
- CHECK a "Delete Template" confirmation dialog names TEMPLATE_NAME. Click "Delete".
- CHECK the TEMPLATE_NAME card is gone from the list.
- Using the External API: `GET /reports/templates`. CHECK TEMPLATE_NAME is no longer included.
        """,
    ),
]


def combine_qa_tests(test_name: str, part_names: list[str]) -> QATest:
    """Run several doclist tests in one Devin session on one case.

    Each test creates its own case and uploads the whole John Doe set, and too
    many of those in parallel leave cases stuck in DRAFT. Combining them means
    one case (one setup) per session; the parts then run one after another.
    Order parts read-only first, so a later part's edits can't break an earlier one.
    """
    by_name = {t["test_name"]: t for t in SINGLE_TESTS}
    objectives, bodies = [], []
    for i, name in enumerate(part_names, 1):
        # A combined session has one login; don't mix in a test that logs out.
        assert by_name[name]["account"] == SHARED_ACCOUNT, name
        prompt = by_name[name]["user_prompt"]
        assert prompt.startswith(QA_PREAMBLE) and prompt.count(DOCLIST_TEST_SETUP) == 1, name
        head, body = prompt[len(QA_PREAMBLE):].split(DOCLIST_TEST_SETUP)
        objective = head.split("## Objective", 1)[1].split("## Login Instructions", 1)[0].strip()
        objectives.append(f"{i}. **{name}**: {objective}")
        body = body.strip()
        body = body[3:].strip() if body.startswith("---") else body
        bodies.append(f"---\n\n# Part {i}: {name}\n\n{body}")

    nl = "\n"
    combined = f"""
## Objective
This session runs {len(part_names)} test parts on ONE case, in this order:
{nl.join(objectives)}

Do the test setup once, then run the parts one after another on the same case.
This overrides the "abort" rule above: if a CHECK fails, record it and continue with
the next step and the next part. Only abort if the setup fails or the app is unusable.
In the structured output, 'success' is true only if every CHECK in every part passed,
and each check's 'part' is the test name of the part it belongs to.

## Login Instructions
{DEVIN_QA_LOGIN_INSTRUCTIONS}

{DOCLIST_TEST_SETUP}

{(nl + nl).join(bodies)}
"""
    return create_qa_test(test_name, combined)


# What runs by default: 5 sessions, 4 of them creating a John Doe case.
# Main user flows only: Devin sessions are expensive. The detailed doc list
# specs above stay selectable by name with --tests.
QA_TESTS: list[QATest] = [
    next(t for t in SINGLE_TESTS if t["test_name"] == name)
    for name in [
        "test-cases",
        "test-doclist",
        "test-case-workspace",
    ]
] + [
    combine_qa_tests(
        "test-chat-chronology-and-versions",
        ["test-chat", "test-chronology", "test-version-management"],
    ),
    next(t for t in SINGLE_TESTS if t["test_name"] == "test-custom-reports"),
]

# Every test that --tests can select by name.
ALL_TESTS: dict[str, QATest] = {t["test_name"]: t for t in SINGLE_TESTS + QA_TESTS}

# Tests with a dedicated account must not share it (see SHARED_ACCOUNT).
_dedicated = [t["account"] for t in ALL_TESTS.values() if t["account"] != SHARED_ACCOUNT]
assert len(_dedicated) == len(set(_dedicated)), _dedicated
