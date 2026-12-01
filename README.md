# Neural Nexus Website

- `index.html` — main Neural Nexus website
- `admin.html` — login/register + lead management page
- `css/style.css` — main website styles
- `css/admin.css` — admin styles
- `js/main.js` — main website interactions
- `js/admin.js` — admin/login/lead interactions

Run `node server.js` and open `http://localhost:5500` to use the site with working forms and admin features. Opening `index.html` directly or hosting only the static files does not provide the `/api/*` endpoints required for submissions.

Accounts, enquiries, payment proofs, and project stages are stored only in the current browser's `localStorage`. They are not shared between browsers or devices, and clearing browser data removes them. The built-in local admin account is `neuralnexus092@gmail.com` with password `neural-nexus-admin`.
