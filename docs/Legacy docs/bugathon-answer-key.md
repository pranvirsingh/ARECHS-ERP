# Bugathon Answer Key

**ORGANIZER ONLY -- Do not share with participants**

**Format:** 2 hours find+fix, 1 hour present
**Bugs:** 15 total (6 easy, 6 medium, 3 hard)
**Max score:** 39 points + first-find bonuses

---

## HARD BUGS (5 pts each)

### H1: Indent approval chain steps start at 2,3 instead of 1,2
- **Type:** Seed data bug (runtime only)
- **File:** `backend/seed_test_hierarchy.py:350-351`
- **Symptom:** Create an indent as neha, submit it. Login as varun (approver). Indent never appears in pending approvals. It's stuck forever.
- **Root cause:** Approval chain for "indent" has step_order values 2 and 3. But ApprovalInstance starts at `current_step=1`. No step with `step_order=1` exists, so `get_pending_for_user` never matches.
- **Fix:** Change step values from `{"step": 2, ...}, {"step": 3, ...}` to `{"step": 1, ...}, {"step": 2, ...}`
- **Verify:** After re-seeding, submit indent as neha, login as varun, see it in pending approvals.
- **Hint:** "The approval code is correct. The problem is in the data that configures the approval chain."

### H2: Test user neha has org_access pointing to SCPL but her role is under RMCPL
- **Type:** Seed data bug (runtime only)
- **File:** `backend/seed_test_hierarchy.py` (UPDATE after line 251)
- **Symptom:** Login as neha@rmc.in. Try to access any procurement page. Get 403 Forbidden on every action.
- **Root cause:** After creating all users with RMCPL org_access, the seed script runs an UPDATE that changes neha's `user_org_access.org_node_id` to SCPL. Her JWT now gets `company_id=SCPL`. But her role was created under RMCPL (`role.company_id = RMCPL_ID`). The `has_permission` check requires `Role.company_id == user.current_company_id`, which fails (RMCPL != SCPL).
- **Fix:** Remove the UPDATE statement that changes neha's org_access to SCPL, or create her role under SCPL.
- **Verify:** After fix + re-seed, login as neha, she can access procurement pages normally.
- **Hint:** "Compare neha's entry in user_org_access with the company_id on her role."

### H3: Shared masters only work for superadmin users
- **Type:** Pre-existing code bug (runtime -- need to test as non-superadmin)
- **File:** `backend/app/core/dependencies.py:207` (the line with `and user.is_superadmin`)
- **Symptom:** Login as priya@rmc.in (manager, RMCPL). Go to Sales > Contacts. See only RMCPL contacts. Login as admin (superadmin). See RMCPL + SCPL contacts. Business rule says both should see the shared view.
- **Root cause:** `get_shared_master_org_nodes()` has `if current_code in ("RMCPL", "SCPL") and user.is_superadmin:` -- the shared logic is gated on superadmin.
- **Fix:** Remove `and user.is_superadmin` or add a non-superadmin branch that also returns both company subtrees.
- **Verify:** Login as priya, see contacts from both RMCPL and SCPL.
- **Hint:** "The shared master function has an extra condition. Compare what superadmin vs regular user sees on the contacts page."

---

## MEDIUM BUGS (3 pts each)

### M1: JWT tokens expire instantly (JWT_ACCESS_EXPIRE_MINUTES=0)
- **Type:** Config bug (runtime -- hits during setup)
- **File:** `.env.example:13`
- **Symptom:** App works but is painfully slow. Every API call triggers a token refresh. Network tab shows constant POST to `/api/auth/refresh`.
- **Fix:** Change `JWT_ACCESS_EXPIRE_MINUTES=0` to `JWT_ACCESS_EXPIRE_MINUTES=30`
- **Hint:** "Look at the actual values in your .env file, not just the variable names."

### M2: docker-compose NEXT_PUBLIC_API_URL points to docker-internal hostname
- **Type:** Config bug (runtime -- hits during setup)
- **File:** `docker-compose.yml:58`
- **Symptom:** Running `npm run dev` for frontend, all API calls fail. Browser console shows failed fetch to `http://backend:8000`. The hostname `backend` only resolves inside Docker network.
- **Fix:** Change `http://backend:8000` to `http://localhost:8000`
- **Hint:** "The frontend is trying to reach a hostname that only exists inside Docker."

### M3: Swapped status badge colors on indents page
- **Type:** Planted UI bug (runtime -- visible in browser)
- **File:** `frontend/app/(app)/procurement/indents/page.tsx:34-35`
- **Symptom:** Go to Procurement > Indents. Approved indents show RED badges. Rejected indents show GREEN badges.
- **Fix:** Swap `approved: "error"` to `"success"` and `rejected: "success"` to `"error"`
- **Hint:** "The badge colors don't match their meaning."

### M4: Dashboard API path typo
- **Type:** Planted frontend bug (runtime -- visible immediately)
- **File:** `frontend/app/(app)/dashboard/page.tsx`
- **Symptom:** Login, land on dashboard. KPI cards and pending approvals section is blank/empty. No error shown to user. Network tab shows 404 on the dashboard API call.
- **Fix:** Correct the API path (check what the backend actually serves at `/api/admin/dashboard` or similar).
- **Hint:** "Check the browser Network tab for failed requests on the dashboard page."

### M5: scalar_one() crashes in approval service
- **Type:** Pre-existing code bug
- **File:** `backend/app/core/services/approval_service.py:72`
- **Symptom:** Call approve/reject endpoint with a non-existent or already-processed approval instance ID. Server returns 500 Internal Server Error instead of a meaningful error.
- **Fix:** Change `instance = result.scalar_one()` to `instance = result.scalar_one_or_none()` and add `if not instance: raise ValueError("Approval instance not found")`
- **Hint:** "What happens when an ORM query expects exactly one result but finds none?"

### M6: Missing selectinload on PO list causes MissingGreenlet
- **Type:** Pre-existing code bug
- **File:** `backend/app/modules/procurement/services.py` -- `list_pos()` method
- **Symptom:** Go to Procurement > Purchase Orders. Page may crash with 500 error. Backend logs show `MissingGreenlet: greenlet_spawn has not been called`. Or PO items show as empty.
- **Fix:** Add `.options(selectinload(PurchaseOrder.items))` to the query in `list_pos()`.
- **Hint:** "Async SQLAlchemy can't lazy-load relationships. They need to be loaded upfront."

---

## EASY BUGS (1 pt each)

### E1: datetime.utcnow() produces naive datetime (quality module)
- **File:** `backend/app/modules/quality/services.py:270,285,318`
- **Symptom:** Approval timestamps may cause comparison issues with timezone-aware fields.
- **Fix:** Replace `datetime.utcnow()` with `datetime.now(timezone.utc)`
- **Hint:** "grep for utcnow"

### E2: datetime.utcnow() produces naive datetime (admin module)
- **File:** `backend/app/modules/admin/router.py:705,710`
- **Fix:** Same as E1.

### E3: _parse_time() accepts invalid time values like "99:99"
- **File:** `backend/app/modules/production/services.py:51-55`
- **Symptom:** Creating a batch with time "99:99" doesn't error. Stores garbage data.
- **Fix:** Add bounds check: `if not (0 <= hour < 24 and 0 <= minute < 60): return None`
- **Hint:** "What happens if someone enters an impossible time?"

### E4: timeout_seconds parameter accepted but never applied
- **File:** `backend/app/modules/reporting/text_to_sql.py:144`
- **Symptom:** Long-running queries never time out regardless of the parameter value.
- **Fix:** Apply the timeout to the database execution.
- **Hint:** "The function accepts a timeout parameter. Does it use it?"

### E5: useEffect dependencies don't reset page when filters change
- **File:** Multiple frontend list pages
- **Symptom:** On page 2, change a filter. Data reloads for new filter but pagination still shows page 2. Results may be empty or wrong.
- **Fix:** Add `setPage(1)` when filter/scope changes.
- **Hint:** "Change a filter while on page 2 of any list."

### E6: Vendor list error silently swallowed
- **File:** `frontend/app/(app)/procurement/vendors/page.tsx`
- **Symptom:** If backend is down or API errors, vendor list shows empty with no error message. User has no idea what went wrong.
- **Fix:** Show an error message in the catch block instead of `.catch(() => {})`.
- **Hint:** "What feedback does the user get when the vendors API fails?"

---

## Bug Distribution

| Discovery Method | Bugs | Points |
|-----------------|------|--------|
| Hits you during setup | M1, M2 | 6 |
| Visible by looking at the UI | M3, M4, E5 | 7 |
| Must test as non-superadmin | H2, H3 | 10 |
| Must test multi-step workflows | H1 | 5 |
| Code review / AI scan | M5, M6, E1-E4, E6 | 11 |
| **Total** | **15** | **39** |

## Hint Bank (give one at a time, -1 point each)

| Bug | Hint |
|-----|------|
| H1 | "The approval code is correct. The problem is in the data." |
| H2 | "Compare neha's org_access entry with her role's company_id." |
| H3 | "What does a non-superadmin see vs superadmin on shared master pages?" |
| M1 | "Check the numeric values in your .env file." |
| M2 | "What hostname does the frontend use to reach the backend?" |
| M3 | "Do the badge colors match their meaning?" |
| M4 | "Open browser Network tab on the dashboard." |
| M5 | "What if the approval instance doesn't exist?" |
| M6 | "The error message mentions greenlet. That's an async ORM issue." |
