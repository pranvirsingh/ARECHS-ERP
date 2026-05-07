# Bugathon Scoring Sheet

**Date:** _______________
**Format:** 2 hours find+fix | 1 hour presentations

## Teams

| Team | Members | Final Score |
|------|---------|-------------|
| Team 1 | | |
| Team 2 | | |
| Team 3 | | |
| Team 4 | | |

## Bug Tracker

### Hard (5 pts each)

| Bug | Description | T1 | T2 | T3 | T4 | First |
|-----|-------------|----|----|----|----|-------|
| H1 | Indent approval steps 2,3 (should be 1,2) | | | | | |
| H2 | Neha org_access SCPL vs role RMCPL | | | | | |
| H3 | Shared masters only for superadmin | | | | | |

### Medium (3 pts each)

| Bug | Description | T1 | T2 | T3 | T4 | First |
|-----|-------------|----|----|----|----|-------|
| M1 | JWT expire = 0 in .env | | | | | |
| M2 | docker-compose wrong API URL | | | | | |
| M3 | Swapped badge colors (approved=red) | | | | | |
| M4 | Dashboard API path typo (404) | | | | | |
| M5 | scalar_one() crashes on missing approval | | | | | |
| M6 | Missing selectinload PO list | | | | | |

### Easy (1 pt each)

| Bug | Description | T1 | T2 | T3 | T4 |
|-----|-------------|----|----|----|----|
| E1 | utcnow() naive datetime (quality) | | | | |
| E2 | utcnow() naive datetime (admin) | | | | |
| E3 | _parse_time no range check | | | | |
| E4 | timeout_seconds unused | | | | |
| E5 | useEffect no page reset on filter | | | | |
| E6 | Vendor error swallowed | | | | |

## Report Completeness Check

Each bug report must have ALL 5 sections. Mark Y/N:

| Section | Required |
|---------|----------|
| Symptom (screenshot) | Y |
| Reproduction steps | Y |
| Root cause (file + line) | Y |
| Fix (exact change) | Y |
| Verification (screenshot after fix) | Y |

**Incomplete reports = 0 points for that bug.**

## Hints Used (-1 pt each)

| Team | Bug | Hint Given |
|------|-----|-----------|
| | | |
| | | |
| | | |

## Final Scores

| Team | Easy (/6) | Medium (/18) | Hard (/15) | First Bonus | Hints | Total (/39) |
|------|-----------|-------------|-----------|------------|-------|-------------|
| T1 | | | | | | |
| T2 | | | | | | |
| T3 | | | | | | |
| T4 | | | | | | |

## Presentation Scoring (1 hour)

Each team: 15 min presentation. Score 1-10 on each:

| Criteria | T1 | T2 | T3 | T4 |
|----------|----|----|----|----|
| Thought process and approach | | | | |
| Debugging methodology | | | | |
| Tool usage and efficiency | | | | |
| Communication and clarity | | | | |
| Teamwork and role division | | | | |
| **Presentation Total (/50)** | | | | |

## Grand Total

| Team | Bug Score (/39) | Presentation (/50) | Grand Total (/89) | Rank |
|------|----------------|-------------------|-------------------|------|
| T1 | | | | |
| T2 | | | | |
| T3 | | | | |
| T4 | | | | |
