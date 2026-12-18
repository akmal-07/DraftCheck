# DraftCheck — Winter Hacks 2026

**Test one cold spot before you pay to fix it.**

DraftCheck gives a renter a matched before-and-after comparison of tissue movement at a closed window. The renter can send the report link to their PG owner or landlord.

## One flow

1. Prop the phone up and hang a narrow tissue strip near the suspected seam, inside the on-screen guide.
2. Record three seconds before temporarily covering the seam with removable painter's tape. Keep vents clear and leave the phone and strip in place.
3. Record three seconds after. Compare the movement traces and read the verdict. If the capture has too few usable frames or the scene shifts, retake both samples.
4. Copy the report link. The recipient opens the same traces and verdict on their phone.

## AWS deployment

1. Create an on-demand DynamoDB table named `draftcheck-reports` with string partition key `id`.
2. Create a Python 3.12 Lambda. Set its handler to `lambda_function.handler` and its environment variable `TABLE_NAME` to `draftcheck-reports`. Grant the execution role `dynamodb:PutItem` and `dynamodb:GetItem` on that table.
3. Upload the ZIP created from the repository root:

   ```sh
   zip draftcheck-lambda.zip lambda_function.py index.html
   ```

4. Create a Function URL with auth type **NONE** in the Lambda console. Open that HTTPS URL on the phone. The page, API, and shared reports use the same origin.

Lambda serves the UI, compares the traces, and reads or writes reports. DynamoDB stores the traces, verdict, motion ratio, and timestamp under a random report ID. Camera frames stay on the phone. Anyone with a report link can read that report.

For local logic tests, import `lambda_function` and call `handler` with Lambda Function URL-shaped events. With `TABLE_NAME` unset, reports are kept in memory for the lifetime of the process.

## Limits and demo

The browser measures changes between frames in the guide box. Camera shake, motion in the background, and changes in wind or lighting can affect the comparison. The report describes the captures and makes no claims about airflow, temperature, or energy savings.

The planned demo uses a labelled cardboard seam with a fixed fan. Check three untaped-versus-taped runs, then run taped-versus-taped as a control.

AI tools used: Muse and ChatGPT/Codex for idea review and code assistance.
