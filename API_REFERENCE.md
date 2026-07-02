# CellTrack FastAPI Backend - Complete API Reference

**Version**: 1.0.0  
**Base URL**: `/api`  
**Authentication**: JWT Bearer Token (30-day expiry)  
**Database**: PostgreSQL (async via SQLAlchemy)

---

## TABLE OF CONTENTS

1. [Overview](#overview)
2. [Authentication Flow](#authentication-flow)
3. [Database Models & Relationships](#database-models--relationships)
4. [API Endpoints](#api-endpoints)
5. [Role-Based Access Control](#role-based-access-control)
6. [Dashboard Scoping by Role](#dashboard-scoping-by-role)
7. [Public vs Authenticated Endpoints](#public-vs-authenticated-endpoints)
8. [Device & Offline Sync](#device--offline-sync)

---

## OVERVIEW

### Architecture

- **Framework**: FastAPI (async/await, PostgreSQL)
- **ORM**: SQLAlchemy with async support
- **Database**: Neon.tech PostgreSQL (serverless, SSL-enabled)
- **Routers**: 6 main routers (auth, admin, reports, dashboards, notifications, uploads)
- **CORS**: Configured for Vercel/localhost deployments

### Organizational Hierarchy (Mandatory nesting)

```
Region (many zones)
  └─ Zone (many fellowships)
       └─ Fellowship (many senior cells)
            └─ Senior Cell (many cells)
                 └─ Cell (many users/reports)
                      └─ User (with assigned role)
                           └─ CellReport (weekly submissions)
```

---

## AUTHENTICATION FLOW

### 1. Login Endpoint (No auth required)

**Endpoint**: `POST /api/auth/login`

**Request Body**:

```json
{
  "phone": "+237690000000",
  "pin": "123456"
}
```

**Validation**:

- Phone must start with `+` and contain only digits after
- PIN must be exactly 6 digits

**Response** (200 OK):

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "phone": "+237690000000",
    "name": "John Doe",
    "role": "cell_leader",
    "cell_id": "550e8400-e29b-41d4-a716-446655440001",
    "senior_cell_id": "550e8400-e29b-41d4-a716-446655440002",
    "fellowship_id": "550e8400-e29b-41d4-a716-446655440003",
    "zone_id": "550e8400-e29b-41d4-a716-446655440004",
    "cell_name": "Cell Alpha",
    "senior_cell_name": "Senior Cell 1",
    "fellowship_name": "Fellowship A",
    "zone_name": "Zone A",
    "is_active": true,
    "created_at": "2024-01-15T10:30:00Z",
    "last_login": "2024-01-20T14:45:00Z"
  }
}
```

**Error Responses**:

- `401 Unauthorized`: Invalid phone or PIN
- `500 Internal Server Error`: Unexpected login error

### 2. JWT Token Handling

- **Algorithm**: HS256
- **Secret Key**: `JWT_SECRET_KEY` env variable
- **Expiry**: 30 days from issue
- **Token Header**: `Authorization: Bearer <token>`
- **Token Claim**: Contains `sub` (user_id), `exp` (expiration), `iat` (issued at)

### 3. Default User PIN

- **Default PIN**: `123456` (all new users created by admins)
- **PIN Hashing**: bcrypt with 12 rounds
- **PIN Reset**: Via `POST /api/admin/users/{user_id}/reset-pin` (system_admin only)

---

## DATABASE MODELS & RELATIONSHIPS

### Model Hierarchy

| Model            | Primary Key | Foreign Keys                                    | Purpose                                 |
| ---------------- | ----------- | ----------------------------------------------- | --------------------------------------- |
| **Region**       | UUID        | -                                               | Geographic grouping (continent/country) |
| **Zone**         | UUID        | region_id, zonal_pastor_id, zonal_admin_id      | Zone within region                      |
| **Fellowship**   | UUID        | zone_id, pastor_id                              | Group of senior cells                   |
| **SeniorCell**   | UUID        | fellowship_id, leader_id                        | Group of cells                          |
| **Cell**         | UUID        | senior_cell_id, leader_id                       | Smallest org unit                       |
| **User**         | UUID        | cell_id, senior_cell_id, fellowship_id, zone_id | Person with role                        |
| **CellReport**   | UUID        | cell_id, submitted_by_id                        | Weekly report data                      |
| **SyncQueue**    | UUID        | user_id                                         | Offline sync queue                      |
| **Notification** | UUID        | user_id                                         | Push notification records               |

### Key Models Detail

#### Region

```python
id: UUID (primary key)
name: String (unique)
description: Text (nullable)
created_at: DateTime
─ Relationships: zones (one-to-many)
```

#### Zone

```python
id: UUID (primary key)
name: String
location: String (nullable)
description: Text (nullable)
region_id: UUID (FK → Region)
zonal_pastor_id: UUID (FK → User, nullable)
zonal_admin_id: UUID (FK → User, nullable)
created_at: DateTime
─ Unique: (name, region_id)
─ Relationships:
  - region (many-to-one)
  - fellowships (one-to-many)
  - zonal_pastor (one-to-many as pastor)
  - zonal_admin (one-to-many as admin)
```

#### User

```python
id: UUID (primary key)
phone: String (unique)
name: String
pin_hash: String (bcrypt hashed)
role: Enum(cell_leader, senior_cell_leader, fellowship_pastor,
           zonal_pastor, zonal_admin, system_admin)
─ Org Unit Membership (which org I belong to):
  cell_id: UUID (FK → Cell, nullable)
  senior_cell_id: UUID (FK → SeniorCell, nullable)
  fellowship_id: UUID (FK → Fellowship, nullable)
  zone_id: UUID (FK → Zone, nullable)
─ Leadership (what I lead):
  cells_led (reverse FK from Cell.leader_id)
  senior_cells_led (reverse FK from SeniorCell.leader_id)
  fellowships_led (reverse FK from Fellowship.pastor_id)
  zones_as_pastor (reverse FK from Zone.zonal_pastor_id)
  zones_as_admin (reverse FK from Zone.zonal_admin_id)
fcm_token: String (nullable, Firebase Cloud Messaging token)
is_active: Boolean (default: true)
created_at: DateTime
last_login: DateTime (nullable)
─ Relationships:
  - submitted_reports (one-to-many CellReport)
  - sync_queue_items (one-to-many SyncQueue)
  - notifications (one-to-many Notification)
```

#### CellReport

```python
id: UUID (primary key)
cell_id: UUID (FK → Cell)
submitted_by_id: UUID (FK → User, RESTRICT delete)
─ Timing:
  meeting_date: Date
  week_start_date: Date
  week_end_date: Date
  submission_deadline: DateTime
  status: Enum(draft, submitted, late, overdue)
  submitted_at: DateTime (nullable)
  synced_from_offline: Boolean
─ Meeting Details:
  meeting_type: String (Bible Study, Prayer, Evangelism, Planning)
  meeting_duration: Integer (minutes)
  actual_meeting_day: String
  meeting_week: String (Week 1-4)
  bible_class_teachers: JSONB (array)
  activities: JSONB (array of {activity_name, duration_minutes, handler})
─ Attendance:
  total_attendance: Integer
  first_timers: Integer
  new_members: Integer
  number_saved: Integer
  filled_holy_ghost: Integer
  souls_retained: Integer
  souls_won: Integer
  souls_on_tracker: Integer
─ Finances (all Numeric 12,2):
  finance_oblation, finance_offerings, finance_tithes,
  finance_thanksgiving, finance_seed, finance_partnership,
  finance_first_fruits, finance_total
  finance_collected_by: String (nullable)
─ Soul Winning:
  soul_winning_records: JSONB (array of {name, phone, is_first_timer, follow_up_date, response})
─ Text Fields:
  testimonies: Text
  monthly_plans: Text
  challenges: Text
  pastors_remarks: Text
  other_info: Text
─ Photos:
  photo_urls: JSONB (array of URLs from Appwrite)
─ Audit:
  created_at: DateTime
  updated_at: DateTime
─ Unique: (cell_id, week_start_date)
─ Relationships:
  - cell (many-to-one)
  - submitter (many-to-one User)
```

---

## API ENDPOINTS

### HEALTH CHECK

| Method | Endpoint  | Auth | Purpose               |
| ------ | --------- | ---- | --------------------- |
| GET    | `/`       | ✗    | Root health check     |
| GET    | `/health` | ✗    | Detailed health check |

---

### AUTHENTICATION

| Method | Endpoint          | Auth | Body         | Purpose               |
| ------ | ----------------- | ---- | ------------ | --------------------- |
| POST   | `/api/auth/login` | ✗    | LoginRequest | Login via phone + PIN |

**LoginRequest Schema**:

```json
{
  "phone": "string (required, starts with +)",
  "pin": "string (required, 6 digits)"
}
```

**LoginResponse Schema**:

```json
{
  "access_token": "string",
  "token_type": "bearer",
  "user": {
    "id": "string (UUID)",
    "phone": "string",
    "name": "string",
    "role": "cell_leader|senior_cell_leader|fellowship_pastor|zonal_pastor|zonal_admin|system_admin",
    "cell_id": "string (UUID) | null",
    "senior_cell_id": "string (UUID) | null",
    "fellowship_id": "string (UUID) | null",
    "zone_id": "string (UUID) | null",
    "cell_name": "string | null",
    "senior_cell_name": "string | null",
    "fellowship_name": "string | null",
    "zone_name": "string | null",
    "is_active": "boolean",
    "created_at": "string (ISO 8601)",
    "last_login": "string (ISO 8601) | null"
  }
}
```

---

### ADMIN - ZONE MANAGEMENT (System Admin only)

| Method | Endpoint                     | Auth | Purpose             | Required Role     |
| ------ | ---------------------------- | ---- | ------------------- | ----------------- |
| POST   | `/api/admin/zones`           | ✓    | Create zone         | system_admin      |
| GET    | `/api/admin/zones`           | ✓    | List zones (scoped) | any authenticated |
| GET    | `/api/admin/zones/{zone_id}` | ✓    | Get zone details    | zonal_admin+      |
| PATCH  | `/api/admin/zones/{zone_id}` | ✓    | Update zone         | system_admin      |
| DELETE | `/api/admin/zones/{zone_id}` | ✓    | Delete zone         | system_admin      |

**ZoneCreate Request**:

```json
{
  "name": "string (required, max 100)",
  "location": "string (optional, max 255)",
  "description": "string (optional, max 500)"
}
```

**ZoneUpdate Request**:

```json
{
  "name": "string (optional)",
  "location": "string (optional)",
  "description": "string (optional)"
}
```

**ZoneResponse**:

```json
{
  "id": "string (UUID)",
  "name": "string",
  "location": "string | null",
  "description": "string | null",
  "created_at": "string (ISO 8601)"
}
```

---

### ADMIN - FELLOWSHIP MANAGEMENT (Zonal Admin+)

| Method | Endpoint                                 | Auth | Purpose                   | Required Role     |
| ------ | ---------------------------------------- | ---- | ------------------------- | ----------------- |
| POST   | `/api/admin/fellowships`                 | ✓    | Create fellowship         | zonal_admin+      |
| GET    | `/api/admin/fellowships`                 | ✓    | List fellowships (scoped) | any authenticated |
| GET    | `/api/admin/fellowships/{fellowship_id}` | ✓    | Get fellowship            | zonal_admin+      |
| PATCH  | `/api/admin/fellowships/{fellowship_id}` | ✓    | Update fellowship         | zonal_admin+      |
| DELETE | `/api/admin/fellowships/{fellowship_id}` | ✓    | Delete fellowship         | zonal_admin+      |

**FellowshipCreate Request**:

```json
{
  "name": "string (required, max 100)",
  "location": "string (optional)",
  "zone_id": "UUID (required)"
}
```

**FellowshipUpdate Request**:

```json
{
  "name": "string (optional)",
  "location": "string (optional)"
}
```

**FellowshipResponse**:

```json
{
  "id": "string (UUID)",
  "name": "string",
  "location": "string | null",
  "zone_id": "string (UUID)",
  "created_at": "string (ISO 8601)"
}
```

**Query Parameters**:

- `zone_id` (optional): Filter by zone

---

### ADMIN - SENIOR CELL MANAGEMENT (Fellowship Pastor+)

| Method | Endpoint                                   | Auth | Purpose                    | Required Role      |
| ------ | ------------------------------------------ | ---- | -------------------------- | ------------------ |
| POST   | `/api/admin/senior-cells`                  | ✓    | Create senior cell         | fellowship_pastor+ |
| GET    | `/api/admin/senior-cells`                  | ✓    | List senior cells (scoped) | any authenticated  |
| GET    | `/api/admin/senior-cells/{senior_cell_id}` | ✓    | Get senior cell            | fellowship_pastor+ |
| PATCH  | `/api/admin/senior-cells/{senior_cell_id}` | ✓    | Update senior cell         | fellowship_pastor+ |
| DELETE | `/api/admin/senior-cells/{senior_cell_id}` | ✓    | Delete senior cell         | fellowship_pastor+ |

**SeniorCellCreate Request**:

```json
{
  "name": "string (required, max 100)",
  "fellowship_id": "UUID (required)"
}
```

**SeniorCellUpdate Request**:

```json
{
  "name": "string (optional)"
}
```

**SeniorCellResponse**:

```json
{
  "id": "string (UUID)",
  "name": "string",
  "fellowship_id": "string (UUID)",
  "created_at": "string (ISO 8601)"
}
```

**Query Parameters**:

- `fellowship_id` (optional): Filter by fellowship

---

### ADMIN - CELL MANAGEMENT (Fellowship Pastor+)

| Method | Endpoint                     | Auth | Purpose             | Required Role      |
| ------ | ---------------------------- | ---- | ------------------- | ------------------ |
| POST   | `/api/admin/cells`           | ✓    | Create cell         | fellowship_pastor+ |
| GET    | `/api/admin/cells`           | ✓    | List cells (scoped) | any authenticated  |
| GET    | `/api/admin/cells/{cell_id}` | ✓    | Get cell            | fellowship_pastor+ |
| PATCH  | `/api/admin/cells/{cell_id}` | ✓    | Update cell         | fellowship_pastor+ |
| DELETE | `/api/admin/cells/{cell_id}` | ✓    | Delete cell         | fellowship_pastor+ |

**CellCreate Request**:

```json
{
  "name": "string (required, max 100)",
  "senior_cell_id": "UUID (required)",
  "default_meeting_day": "string (monday-sunday, default: monday)",
  "meeting_time": "string (optional, HH:MM format, 24-hour)"
}
```

**CellUpdate Request**:

```json
{
  "name": "string (optional)",
  "default_meeting_day": "string (optional)",
  "meeting_time": "string (optional)"
}
```

**CellResponse**:

```json
{
  "id": "string (UUID)",
  "name": "string",
  "senior_cell_id": "string (UUID)",
  "default_meeting_day": "string",
  "meeting_time": "string (ISO 8601 time) | null",
  "created_at": "string (ISO 8601)"
}
```

**Query Parameters**:

- `senior_cell_id` (optional): Filter by senior cell

---

### ADMIN - USER MANAGEMENT (System Admin only)

| Method | Endpoint                               | Auth | Purpose             | Required Role             |
| ------ | -------------------------------------- | ---- | ------------------- | ------------------------- |
| POST   | `/api/admin/users`                     | ✓    | Create user         | system_admin              |
| GET    | `/api/admin/users`                     | ✓    | List users (scoped) | system_admin, zonal_admin |
| GET    | `/api/admin/users/{user_id}`           | ✓    | Get user            | system_admin              |
| PATCH  | `/api/admin/users/{user_id}`           | ✓    | Update user         | system_admin              |
| DELETE | `/api/admin/users/{user_id}`           | ✓    | Deactivate user     | system_admin              |
| POST   | `/api/admin/users/{user_id}/reset-pin` | ✓    | Reset PIN to 123456 | system_admin              |

**UserCreate Request**:

```json
{
  "phone": "string (required, +XXX format)",
  "name": "string (required, max 100)",
  "role": "system_admin|zonal_admin|zonal_pastor|fellowship_pastor|senior_cell_leader|cell_leader (required)",
  "zone_id": "UUID (required for zonal_admin, zonal_pastor)",
  "fellowship_id": "UUID (required for fellowship_pastor)",
  "senior_cell_id": "UUID (required for senior_cell_leader)",
  "cell_id": "UUID (required for cell_leader)"
}
```

**UserCreateResponse**:

```json
{
  "user_id": "string (UUID)",
  "phone": "string",
  "name": "string",
  "role": "string",
  "initial_pin": "123456",
  "message": "User created. Phone: +237690000000, PIN: 123456. Share with user via WhatsApp."
}
```

**UserUpdate Request**:

```json
{
  "name": "string (optional)",
  "phone": "string (optional)",
  "zone_id": "UUID (optional)",
  "fellowship_id": "UUID (optional)",
  "senior_cell_id": "UUID (optional)",
  "cell_id": "UUID (optional)"
}
```

**User List Response**:

```json
[
  {
    "id": "string (UUID)",
    "phone": "string",
    "name": "string",
    "role": "string",
    "zone_id": "string (UUID) | null",
    "fellowship_id": "string (UUID) | null",
    "senior_cell_id": "string (UUID) | null",
    "cell_id": "string (UUID) | null",
    "is_active": "boolean",
    "created_at": "string (ISO 8601)"
  }
]
```

**Query Parameters**:

- `zone_id` (optional): Filter by zone (zonal_admin restricted to own zone)
- `role` (optional): Filter by role

**User Reset PIN Response**:

```json
{
  "message": "PIN reset to 123456",
  "user_phone": "string",
  "new_pin": "123456"
}
```

---

### REPORTS - CELL REPORT SUBMISSION

| Method | Endpoint                   | Auth | Purpose               | Required Role |
| ------ | -------------------------- | ---- | --------------------- | ------------- |
| POST   | `/api/reports/submit`      | ✓    | Submit cell report    | cell_leader+  |
| GET    | `/api/reports/{report_id}` | ✓    | Get single report     | with access   |
| GET    | `/api/reports`             | ✓    | List reports (scoped) | with access   |

**CellReportSubmit Request**:

```json
{
  "cell_id": "UUID (required)",
  "meeting_date": "date (YYYY-MM-DD)",
  "week_start_date": "date (YYYY-MM-DD)",
  "week_end_date": "date (YYYY-MM-DD)",
  "actual_meeting_day": "string (day name)",
  "meeting_week": "string (Week 1-4)",
  "meeting_type": "string (Bible Study|Prayer Meeting|Evangelism|Planning)",
  "meeting_duration": "integer (minutes)",
  "bible_class_teachers": ["string", ...] (max 4),
  "activities": [
    {
      "activity_name": "string",
      "duration_minutes": "integer",
      "handler": "string (optional)"
    }
  ],
  "total_attendance": "integer",
  "first_timers": "integer",
  "new_members": "integer",
  "number_saved": "integer",
  "filled_holy_ghost": "integer",
  "souls_retained": "integer",
  "souls_won": "integer",
  "souls_on_tracker": "integer",
  "finance_oblation": "number",
  "finance_offerings": "number",
  "finance_tithes": "number",
  "finance_thanksgiving": "number",
  "finance_seed": "number",
  "finance_partnership": "number",
  "finance_first_fruits": "number",
  "finance_collected_by": "string (optional)",
  "testimonies": "string (optional)",
  "monthly_plans": "string (optional)",
  "challenges": "string (optional)",
  "soul_winning_records": [
    {
      "name": "string",
      "phone": "string (optional)",
      "is_first_timer": "boolean",
      "follow_up_date": "date (optional)",
      "response": "string (optional)"
    }
  ],
  "pastors_remarks": "string (optional)",
  "other_info": "string (optional)",
  "photo_urls": ["string", ...]
}
```

**CellReportResponse**:

```json
{
  "id": "string (UUID)",
  "cell_id": "string (UUID)",
  "status": "submitted|late",
  "submitted_at": "string (ISO 8601)",
  "submission_deadline": "string (ISO 8601)",
  "message": "Report submitted on time! or Report submitted late!"
}
```

**Report List Response** (GET /api/reports):

```json
{
  "count": "integer",
  "offset": "integer",
  "limit": "integer",
  "reports": [
    {
      "id": "string (UUID)",
      "cell_id": "string (UUID)",
      "cell_name": "string",
      "senior_cell_id": "string (UUID)",
      "senior_cell_name": "string",
      "fellowship_id": "string (UUID)",
      "fellowship_name": "string",
      "status": "draft|submitted|late|overdue",
      "submitted_at": "string (ISO 8601)",
      "week_start_date": "string (ISO 8601)",
      "total_attendance": "integer",
      "first_timers": "integer",
      "filled_holy_ghost": "integer",
      "new_members": "integer",
      "number_saved": "integer",
      "souls_won": "integer",
      "finance_oblation": "number",
      "finance_offerings": "number",
      "finance_tithes": "number",
      "finance_thanksgiving": "number",
      "finance_seed": "number",
      "finance_partnership": "number",
      "finance_first_fruits": "number",
      "finance_total": "number"
    }
  ]
}
```

**Query Parameters** (GET /api/reports):

- `cell_id` (optional): Filter by cell
- `status` (optional): Filter by status (draft|submitted|late|overdue)
- `week_start` (optional): Filter by week start date
- `limit` (optional, default: 100, max: 1000)
- `offset` (optional, default: 0)

---

### DASHBOARDS - ROLE-SPECIFIC VIEWS

| Method | Endpoint                                                  | Auth | Purpose                      | Role                      |
| ------ | --------------------------------------------------------- | ---- | ---------------------------- | ------------------------- |
| GET    | `/api/dashboards/cell/{cell_id}`                          | ✓    | Cell leader dashboard        | cell_leader+              |
| GET    | `/api/dashboards/senior-cell/{senior_cell_id}`            | ✓    | Senior cell dashboard        | senior_cell_leader+       |
| GET    | `/api/dashboards/senior-cell/{senior_cell_id}/details`    | ✓    | Detailed senior cell view    | senior_cell_leader+       |
| GET    | `/api/dashboards/fellowship/{fellowship_id}`              | ✓    | Fellowship dashboard         | fellowship_pastor+        |
| GET    | `/api/dashboards/fellowship/{fellowship_id}/senior-cells` | ✓    | Fellowship senior cells list | fellowship_pastor+        |
| POST   | `/api/dashboards/fellowship/{fellowship_id}/ping-leader`  | ✓    | Send reminder to leader      | fellowship_pastor+        |
| GET    | `/api/dashboards/zone/{zone_id}`                          | ✓    | Zone dashboard               | zonal_admin, system_admin |

#### Cell Leader Dashboard Response

```json
{
  "dashboard_type": "cell_leader",
  "cell_id": "string (UUID)",
  "cell_name": "string",
  "senior_cell_id": "string (UUID)",
  "week_start": "string (ISO 8601)",
  "week_end": "string (ISO 8601)",
  "has_submitted_this_week": "boolean",
  "status": "draft|submitted|late|overdue|NO_REPORT",
  "total_attendance": "integer",
  "total_souls_won": "integer",
  "new_members": "integer",
  "total_finances": "number",
  "submission_rate_percent": "number (0-100)",
  "cells_reported": "integer",
  "total_cells": "integer",
  "submission_streak": "integer (weeks)",
  "default_meeting_day": "string",
  "meeting_time": "string (ISO 8601 time) | null",
  "next_meeting": "string (e.g., 'Monday, 10:30 AM')"
}
```

#### Senior Cell Dashboard Response

```json
{
  "dashboard_type": "senior_cell_leader",
  "senior_cell_id": "string (UUID)",
  "senior_cell_name": "string",
  "week_start": "string (ISO 8601)",
  "week_end": "string (ISO 8601)",
  "total_cells": "integer",
  "cells_reported": "integer",
  "submission_rate_percent": "number (0-100)",
  "total_attendance": "integer",
  "total_souls_won": "integer",
  "total_finances": "number",
  "cells": [
    {
      "cell_id": "string (UUID)",
      "cell_name": "string",
      "leader_name": "string",
      "status": "SUBMITTED|LATE|NO_REPORT",
      "attendance": "integer",
      "souls_won": "integer",
      "finance": "number"
    }
  ]
}
```

#### Fellowship Dashboard Response

```json
{
  "dashboard_type": "fellowship_pastor",
  "fellowship_id": "string (UUID)",
  "fellowship_name": "string",
  "zone_id": "string (UUID)",
  "period": "week|month|year|all",
  "period_start": "string (ISO 8601)",
  "period_end": "string (ISO 8601)",
  "total_senior_cells": "integer",
  "senior_cells_reported": "integer",
  "total_cells": "integer",
  "cells_reported": "integer",
  "total_attendance": "integer",
  "total_souls_won": "integer",
  "total_finances": "number",
  "submission_rate_percent": "number (0-100)",
  "senior_cells": [
    {
      "senior_cell_id": "string (UUID)",
      "senior_cell_name": "string",
      "leader_name": "string",
      "total_cells": "integer",
      "cells_reported": "integer",
      "submission_rate": "number (0-100)",
      "total_attendance": "integer",
      "total_souls_won": "integer",
      "total_finances": "number"
    }
  ]
}
```

#### Ping Leader Request/Response

**Request**:

```json
{
  "fellowship_id": "UUID",
  "leader_id": "UUID"
}
```

**Response**:

```json
{
  "message": "Notification sent to John Doe",
  "leader_id": "string (UUID)"
}
```

**Query Parameters**:

- `period` (optional, GET dashboards/fellowship/{id}): week|month|year|all (default: week)
- `period` (optional, GET dashboards/senior-cell/{id}/details): week|month|year (default: week)

---

### NOTIFICATIONS

| Method | Endpoint                                  | Auth | Purpose                | Required Role      |
| ------ | ----------------------------------------- | ---- | ---------------------- | ------------------ |
| POST   | `/api/users/fcm-token`                    | ✓    | Register FCM token     | any authenticated  |
| POST   | `/api/notifications/send-nudge/{cell_id}` | ✓    | Send manual reminder   | fellowship_pastor+ |
| GET    | `/api/notifications`                      | ✓    | Get user notifications | any authenticated  |

**FCM Token Update Request**:

```json
{
  "fcm_token": "string"
}
```

**FCM Token Update Response**:

```json
{
  "success": true,
  "message": "FCM token updated",
  "user_id": "string (UUID)"
}
```

**Send Nudge Request**:

```json
{
  "cell_id": "UUID (path param)",
  "message": "string (query param or body)"
}
```

**Send Nudge Response**:

```json
{
  "success": true,
  "cell_name": "string",
  "leader_name": "string",
  "message": "string"
}
```

**Notifications List Response**:

```json
{
  "count": "integer",
  "offset": "integer",
  "limit": "integer",
  "notifications": [
    {
      "id": "string (UUID)",
      "message": "string",
      "type": "submission_reminder|overdue_alert|manual_nudge|meeting_reminder|late_alert",
      "is_read": "boolean",
      "created_at": "string (ISO 8601)"
    }
  ]
}
```

**Query Parameters** (GET /api/notifications):

- `limit` (optional, default: 50, max: 500)
- `offset` (optional, default: 0)

---

### UPLOADS - REPORT PHOTOS (Appwrite Integration)

| Method | Endpoint                    | Auth | Purpose                  | Required Role |
| ------ | --------------------------- | ---- | ------------------------ | ------------- |
| POST   | `/api/uploads/report-photo` | ✓    | Upload cell report photo | cell_leader+  |

**File Upload Constraints**:

- Only image files (content-type: image/\*)
- Maximum size: 8MB
- Required multipart/form-data

**Upload Response**:

```json
{
  "file_id": "string (UUID hex)",
  "url": "https://appwrite.endpoint/storage/buckets/bucket_id/files/file_id/view?project=project_id"
}
```

**Error Responses**:

- `400 Bad Request`: Only image files allowed | Image must be 8MB or smaller
- `500 Internal Server Error`: Appwrite storage not configured
- `502 Bad Gateway`: Photo upload failed

---

## ROLE-BASED ACCESS CONTROL

### Role Hierarchy (Top → Bottom)

```
1. system_admin (superuser - can see/do everything)
   ↓
2. zonal_admin (zone-scoped admin)
   ↓
3. zonal_pastor (zone-scoped pastor - view only)
   ↓
4. fellowship_pastor (fellowship-scoped manager)
   ↓
5. senior_cell_leader (senior cell leader)
   ↓
6. cell_leader (cell leader)
```

### Permission Matrix

| Permission                 | system_admin | zonal_admin | zonal_pastor | fellowship_pastor | senior_cell_leader | cell_leader |
| -------------------------- | :----------: | :---------: | :----------: | :---------------: | :----------------: | :---------: |
| Create Zone                |      ✓       |      ✗      |      ✗       |         ✗         |         ✗          |      ✗      |
| Create Fellowship          |      ✓       |      ✓      |      ✗       |         ✗         |         ✗          |      ✗      |
| Create Senior Cell         |      ✓       |      ✓      |      ✗       |         ✓         |         ✗          |      ✗      |
| Create Cell                |      ✓       |      ✓      |      ✗       |         ✓         |         ✗          |      ✗      |
| Create User                |      ✓       |      ✗      |      ✗       |         ✗         |         ✗          |      ✗      |
| View All Reports           |      ✓       |  Own Zone   |   Own Zone   |  Own Fellowship   |  Own Senior Cell   |  Own Cell   |
| Submit Report              |      ✓       |      ✓      |      ✗       |         ✓         |         ✓          |      ✓      |
| View Cell Dashboard        |      ✓       |      ✓      |      ✓       |         ✓         |         ✓          |      ✓      |
| View Senior Cell Dashboard |      ✓       |      ✓      |      ✓       |         ✓         |         ✓          |      ✗      |
| View Fellowship Dashboard  |      ✓       |      ✓      |      ✓       |         ✓         |         ✗          |      ✗      |
| View Zone Dashboard        |      ✓       |      ✓      |      ✗       |         ✗         |         ✗          |      ✗      |
| Send Nudge to Leaders      |      ✓       |      ✓      |      ✗       |         ✓         |         ✗          |      ✗      |
| Upload Report Photos       |      ✓       |      ✓      |      ✗       |         ✓         |         ✓          |      ✓      |

### Access Control Implementation

**Security Module** (`utils/security.py`):

```python
# Role constants
SYSTEM_ROLES = {"system_admin"}
ZONE_ROLES = {"zonal_admin", "zonal_pastor"}
FELLOWSHIP_ROLES = {"fellowship_pastor"}
SENIOR_CELL_ROLES = {"senior_cell_leader"}
CELL_ROLES = {"cell_leader"}

# Access functions
async def can_access_zone(user, zone_id)
async def can_access_fellowship(session, user, fellowship_id)
async def can_access_senior_cell(session, user, senior_cell_id)
async def can_access_cell(session, user, cell_id)
async def can_access_report(session, user, report_id)

# Scoped query builders
scoped_zone_query(query, user)
scoped_fellowship_query(query, user)
scoped_senior_cell_query(query, user)
scoped_cell_query(query, user)
scoped_report_query(query, user)
```

---

## DASHBOARD SCOPING BY ROLE

### Cell Leader Dashboard

- **Scope**: Own cell only
- **Data**: Current week report, submission streak, meeting schedule
- **Permissions**: Read own cell data, submit reports
- **Period Filtering**: N/A (always current week)

### Senior Cell Leader Dashboard

- **Scope**: All cells in own senior cell
- **Data**: Cell statuses, total aggregates, submission rate
- **Permissions**: Read all child cells, send nudges
- **Period Filtering**: N/A (always current week)
- **Additional Endpoint**: `/api/dashboards/senior-cell/{id}/details` supports period filtering

### Fellowship Pastor Dashboard

- **Scope**: All senior cells in own fellowship
- **Data**: Senior cell statuses, total aggregates, submission rate
- **Permissions**: Read all child senior cells & cells, send nudges
- **Period Filtering**: `period=week|month|year|all` (default: week)
- **Additional Endpoints**:
  - `/api/dashboards/fellowship/{id}/senior-cells` - List with stats
  - `/api/dashboards/fellowship/{id}/ping-leader` - Send reminders

### Zonal Admin Dashboard

- **Scope**: All fellowships in own zone
- **Data**: Fellowship aggregates, total attendance, souls won, finances
- **Permissions**: Full admin access within zone, create/manage resources
- **Period Filtering**: N/A (comprehensive zone view)

### System Admin Dashboard

- **Scope**: All zones, all data
- **Data**: System-wide analytics, all reports
- **Permissions**: Full system access, user management

### Scoping Logic

**Role-Based Query Filtering**:

```python
def scoped_report_query(query, user):
    if user.role == "system_admin":
        return query  # See all
    elif user.role == "zonal_admin":
        # See all reports in own zone
        return query.join(...).where(Fellowship.zone_id == user.zone_id)
    elif user.role == "fellowship_pastor":
        # See all reports in own fellowship
        return query.join(...).where(SeniorCell.fellowship_id == user.fellowship_id)
    elif user.role == "senior_cell_leader":
        # See all reports in own senior cell
        return query.where(Cell.senior_cell_id == user.senior_cell_id)
    elif user.role == "cell_leader":
        # See only own cell reports
        return query.where(CellReport.cell_id == user.cell_id)
```

---

## PUBLIC VS AUTHENTICATED ENDPOINTS

### Public Endpoints (No JWT required)

| Method | Endpoint          | Purpose             |
| ------ | ----------------- | ------------------- |
| GET    | `/`               | Root health check   |
| GET    | `/health`         | Health status       |
| POST   | `/api/auth/login` | Login (phone + PIN) |

**Note**: There are NO public endpoints for fetching zones, fellowships, senior cells, or cells before login. All organizational data requires authentication.

### All Other Endpoints

**Require**: `Authorization: Bearer <jwt_token>` header

**Token Structure**:

```
Header: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9
Payload: {
  "sub": "user_id (UUID string)",
  "exp": 1234567890,
  "iat": 1234567890
}
Signature: (HS256 signed)
```

---

## DEVICE & OFFLINE SYNC

### FCM (Firebase Cloud Messaging) Token Registration

**Purpose**: Enable push notifications to mobile devices

**Endpoint**: `POST /api/users/fcm-token`

**Request**:

```json
{
  "fcm_token": "string (Firebase FCM token)"
}
```

**Storage**:

- Stored in `User.fcm_token` column (String, 255 chars)
- Used for sending push notifications

**Notification Types**:

- `submission_reminder` - Remind leaders to submit
- `overdue_alert` - Alert for overdue reports
- `manual_nudge` - Manual notification from pastor
- `meeting_reminder` - Meeting day reminder
- `late_alert` - Report submitted late alert

### Offline Sync Queue

**Purpose**: Queue reports submitted offline for later sync

**Model**: `SyncQueue`

```python
id: UUID
user_id: UUID (FK → User)
report_data: JSONB (serialized report)
retry_count: Integer (current retry count)
last_error: Text (error message)
created_at: DateTime
```

**Mechanism**:

- Mobile app stores reports locally if offline
- Sends to sync queue endpoint when regaining connectivity
- Backend retries syncing with exponential backoff
- `synced_from_offline` flag set on CellReport

**Status Tracking**:

- `CellReport.synced_from_offline` = true/false
- Tracks which reports came from offline queue

### Device Tracking Features

1. **FCM Token Storage** (`User.fcm_token`)
   - Registered per device/user combination
   - Used for targeted push notifications

2. **Last Login Tracking** (`User.last_login`)
   - Updated on every successful login
   - Helps identify active/inactive users

3. **Offline Report Queue**
   - Automatic retry on connectivity restore
   - Error logging for debugging sync issues

### Push Notification System

**Notifications Table**:

```python
id: UUID
user_id: UUID (FK → User)
message: Text
type: Enum (submission_reminder, overdue_alert, manual_nudge, meeting_reminder, late_alert)
fcm_token: String (device token)
fcm_message_id: String (Firebase response ID)
is_read: Boolean
is_sent: Boolean
sent_at: DateTime
created_at: DateTime
```

**Notification Endpoints**:

- `POST /api/users/fcm-token` - Register device
- `POST /api/notifications/send-nudge/{cell_id}` - Send manual notification
- `GET /api/notifications` - Retrieve user notifications

---

## ERROR HANDLING

### Standard HTTP Status Codes

| Status                    | Scenario                                |
| ------------------------- | --------------------------------------- |
| 200 OK                    | Successful request                      |
| 201 Created               | Resource created                        |
| 400 Bad Request           | Invalid input data                      |
| 401 Unauthorized          | Missing/invalid auth token              |
| 403 Forbidden             | Insufficient permissions                |
| 404 Not Found             | Resource not found                      |
| 409 Conflict              | Duplicate resource (e.g., phone exists) |
| 500 Internal Server Error | Server error                            |
| 502 Bad Gateway           | External service error (Appwrite)       |

### Error Response Format

```json
{
  "detail": "string (human-readable error message)"
}
```

---

## RATE LIMITING & PERFORMANCE

- **List Endpoints**: Default limit 100, max 1000
- **Session Pool**: NullPool (serverless compatible)
- **DB Connection**: Neon.tech PostgreSQL with SSL
- **Async**: Full async/await support for concurrency
- **Keep-Alive**: 5-minute ping to prevent cold starts

---

## DEPLOYMENT

- **Host**: Render.com (free tier with keep-alive)
- **Database**: Neon.tech PostgreSQL (serverless)
- **Frontend**: Vercel (CORS configured)
- **Storage**: Appwrite (photo uploads)
- **Notifications**: Firebase Cloud Messaging
- **Environment Variables**:
  - `DATABASE_URL` - Neon PostgreSQL connection string
  - `JWT_SECRET_KEY` - HS256 signing key
  - `APPWRITE_ENDPOINT` - Appwrite API endpoint
  - `APPWRITE_PROJECT_ID` - Appwrite project ID
  - `APPWRITE_API_KEY` - Appwrite API key
  - `APPWRITE_BUCKET_ID` - Appwrite storage bucket

---

## QUICK START

### Login Flow

```bash
# 1. Login
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "phone": "+237690000000",
    "pin": "123456"
  }'

# Response includes access_token

# 2. Use token for all subsequent requests
curl -X GET http://localhost:8000/api/dashboards/cell/{cell_id} \
  -H "Authorization: Bearer <access_token>"
```

### Create User Flow (System Admin)

```bash
curl -X POST http://localhost:8000/api/admin/users \
  -H "Authorization: Bearer <admin_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "phone": "+237690123456",
    "name": "John Doe",
    "role": "cell_leader",
    "cell_id": "550e8400-e29b-41d4-a716-446655440001"
  }'

# Response includes default PIN: 123456
```

### Submit Report Flow (Cell Leader)

```bash
curl -X POST http://localhost:8000/api/reports/submit \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "cell_id": "550e8400-e29b-41d4-a716-446655440001",
    "meeting_date": "2024-01-15",
    "week_start_date": "2024-01-15",
    "week_end_date": "2024-01-21",
    "actual_meeting_day": "monday",
    "meeting_week": "Week 1",
    "meeting_type": "Bible Study",
    "meeting_duration": 120,
    "total_attendance": 45,
    "souls_won": 3,
    "finance_total": 15000
  }'
```

---

## USEFUL NOTES

- **All UUIDs** are in standard UUID4 format
- **All timestamps** are in ISO 8601 format with timezone
- **All dates** are in YYYY-MM-DD format
- **Financial fields** are stored as Numeric(12,2) for precision
- **Phone numbers** must include country code (e.g., +237)
- **Weekly reports** are automatically scoped to Sunday→Saturday weeks
- **Submission deadline** is calculated based on meeting date
- **Report status** is auto-determined (submitted vs late) based on deadline
- **Access control** is enforced at both endpoint and query level
- **Cascading deletes** are configured for org hierarchy (delete zone → deletes all child resources)

---

**API Reference Version**: 1.0.0  
**Last Updated**: 2024-01-20  
**Status**: Production
