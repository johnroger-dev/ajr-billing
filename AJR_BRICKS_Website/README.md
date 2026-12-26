# A.J.R. BRICKS Billing Website

## Run on macOS
1. Install Python 3.11+.
2. Open Terminal and enter the extracted project folder.
3. Run `chmod +x run_macos.command`.
4. Double-click `run_macos.command`, or run `./run_macos.command` in Terminal.
5. Open http://127.0.0.1:5000 in your browser.

The SQLite database is stored in `~/.ajr_bricks/ajr_bricks.sqlite3`, outside the project folder.

## Included
Dashboard, invoice creation, local CGST/SGST and interstate IGST calculation, A3 portrait PDF invoice downloads, invoice history/search, customers, products, missing bill-number tracking, monthly reports and database backup.

## Important
This is a local starter conversion, not an audited accounting product. Test print layout and tax treatment with your accountant before statutory use. It binds only to localhost and is not exposed to the internet. Add authentication, CSRF protection, secure secret management and HTTPS before any network deployment. Back up the database regularly.
