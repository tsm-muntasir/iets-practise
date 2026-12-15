"""identity: users, auth sessions and tokens, profiles, preferences, goals, RBAC, audit log

Revision ID: 0001_identity
Revises:
Create Date: 2026-12-15
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0001_identity"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = sa.Uuid(as_uuid=True)
NOW = sa.text("now()")
GEN_UUID = sa.text("gen_random_uuid()")


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")

    op.create_table(
        "users",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("email", pg.CITEXT(), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True)),
        sa.Column("password_hash", sa.String(255)),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("deletion_scheduled_at", sa.DateTime(timezone=True)),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("terms_version", sa.String(20), nullable=False),
        sa.Column("age_confirmed_at", sa.DateTime(timezone=True), nullable=False),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'pending_deletion')", name="ck_users_status_valid"
        ),
    )
    op.create_index("ix_users_status", "users", ["status"])

    op.create_table(
        "oauth_accounts",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_user_id", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_oauth_accounts"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_oauth_accounts_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "provider", "provider_user_id", name="uq_oauth_accounts_provider_provider_user_id"
        ),
        sa.CheckConstraint("provider IN ('google')", name="ck_oauth_accounts_provider_valid"),
    )
    op.create_index("ix_oauth_accounts_user_id", "oauth_accounts", ["user_id"])

    op.create_table(
        "auth_sessions",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("family_id", UUID, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("user_agent", sa.String(300)),
        sa.Column("ip", sa.String(45)),
        _ts("created_at"),
        _ts("last_used_at"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_reason", sa.String(30)),
        sa.Column("replaced_by_id", UUID),
        sa.PrimaryKeyConstraint("id", name="pk_auth_sessions"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_auth_sessions_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"],
            ["auth_sessions.id"],
            name="fk_auth_sessions_replaced_by_id_auth_sessions",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_family_id", "auth_sessions", ["family_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])

    op.create_table(
        "auth_tokens",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_auth_tokens"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_auth_tokens_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("token_hash", name="uq_auth_tokens_token_hash"),
        sa.CheckConstraint(
            "purpose IN ('verify_email', 'reset_password')", name="ck_auth_tokens_purpose_valid"
        ),
    )
    op.create_index("ix_auth_tokens_user_id_purpose", "auth_tokens", ["user_id", "purpose"])

    op.create_table(
        "user_profiles",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("native_language", sa.String(60)),
        sa.Column("country", sa.String(2)),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("current_level", sa.String(2)),
        sa.Column("ielts_status", sa.String(20)),
        sa.Column("ielts_module", sa.String(10)),
        sa.Column("target_band", sa.Numeric(2, 1)),
        sa.Column("exam_date", sa.Date()),
        sa.Column("daily_minutes", sa.Integer()),
        sa.Column("onboarding_completed_at", sa.DateTime(timezone=True)),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("user_id", name="pk_user_profiles"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_profiles_user_id_users", ondelete="CASCADE"
        ),
        sa.CheckConstraint(
            "current_level IS NULL OR current_level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')",
            name="ck_user_profiles_current_level_valid",
        ),
        sa.CheckConstraint(
            "ielts_status IS NULL OR ielts_status IN ('not_planning', 'preparing', 'booked', 'taken')",
            name="ck_user_profiles_ielts_status_valid",
        ),
        sa.CheckConstraint(
            "ielts_module IS NULL OR ielts_module IN ('academic', 'general')",
            name="ck_user_profiles_ielts_module_valid",
        ),
        sa.CheckConstraint(
            "target_band IS NULL OR (target_band >= 0 AND target_band <= 9 AND (target_band * 2) = floor(target_band * 2))",
            name="ck_user_profiles_target_band_half_steps",
        ),
        sa.CheckConstraint(
            "daily_minutes IS NULL OR daily_minutes IN (5, 10, 15, 30, 60)",
            name="ck_user_profiles_daily_minutes_valid",
        ),
    )

    op.create_table(
        "user_preferences",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("accent", sa.String(5), nullable=False, server_default="en-GB"),
        sa.Column("tts_voice", sa.String(60)),
        sa.Column("feedback_mode", sa.String(10), nullable=False, server_default="natural"),
        sa.Column("recording_retention_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("email_reminders", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("reminder_time", sa.Time()),
        sa.Column("ai_training_consent", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("user_id", name="pk_user_preferences"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_preferences_user_id_users", ondelete="CASCADE"
        ),
        sa.CheckConstraint("accent IN ('en-GB', 'en-US')", name="ck_user_preferences_accent_valid"),
        sa.CheckConstraint(
            "feedback_mode IN ('instant', 'natural')", name="ck_user_preferences_feedback_mode_valid"
        ),
        sa.CheckConstraint(
            "recording_retention_days BETWEEN 0 AND 365", name="ck_user_preferences_retention_range"
        ),
    )

    op.create_table(
        "learning_goals",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("goal_type", sa.String(20), nullable=False),
        sa.Column("weekly_target_minutes", sa.Integer()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_learning_goals"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_learning_goals_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("user_id", "goal_type", name="uq_learning_goals_user_id_goal_type"),
        sa.CheckConstraint(
            "goal_type IN ('conversation', 'ielts_speaking', 'pronunciation', 'grammar', 'vocabulary', 'fluency', 'job_interview')",
            name="ck_learning_goals_goal_type_valid",
        ),
    )

    op.create_table(
        "roles",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("description", sa.String(200)),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )
    op.create_table(
        "permissions",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("description", sa.String(200)),
        sa.PrimaryKeyConstraint("id", name="pk_permissions"),
        sa.UniqueConstraint("code", name="uq_permissions_code"),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", UUID, nullable=False),
        sa.Column("permission_id", UUID, nullable=False),
        sa.PrimaryKeyConstraint("role_id", "permission_id", name="pk_role_permissions"),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name="fk_role_permissions_role_id_roles", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name="fk_role_permissions_permission_id_permissions",
            ondelete="CASCADE",
        ),
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("role_id", UUID, nullable=False),
        sa.Column("granted_by", UUID),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("user_id", "role_id", name="pk_user_roles"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_roles_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name="fk_user_roles_role_id_roles", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["granted_by"], ["users.id"], name="fk_user_roles_granted_by_users", ondelete="SET NULL"
        ),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("actor_user_id", UUID),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(40)),
        sa.Column("entity_id", sa.String(64)),
        sa.Column("ip", sa.String(45)),
        sa.Column("user_agent", sa.String(300)),
        sa.Column("metadata", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], name="fk_audit_logs_actor_user_id_users", ondelete="SET NULL"
        ),
    )
    op.create_index("ix_audit_logs_actor_user_id_created_at", "audit_logs", ["actor_user_id", "created_at"])
    op.create_index("ix_audit_logs_entity_type_entity_id", "audit_logs", ["entity_type", "entity_id"])
    op.create_index("ix_audit_logs_action_created_at", "audit_logs", ["action", "created_at"])

    _seed_rbac()


# ---- seed data (frozen copy, migrations must not import application code) ------------------------
ROLES = {
    "learner": "Default role for every learner",
    "admin": "Full administrative access",
    "content_manager": "Manages questions, cue cards and exercises",
    "support": "Read-only support access to users",
    "teacher": "Reserved for the Institutional plan",
}
PERMISSIONS = {
    "admin:users:read": "View users",
    "admin:users:write": "Suspend, reactivate and edit users",
    "admin:content:read": "View managed content",
    "admin:content:write": "Create and edit managed content",
    "admin:plans:write": "Edit plans, limits and promotional codes",
    "admin:payments:read": "View payments and subscriptions",
    "admin:payments:approve": "Approve or reject manual payments",
    "admin:system:read": "View provider status, usage and logs",
    "admin:system:write": "Change limits and feature flags",
    "admin:audit:read": "View the audit log",
    "calibration:manage": "Manage score calibration samples and ratings",
}
ROLE_PERMISSIONS = {
    "admin": list(PERMISSIONS),
    "content_manager": ["admin:content:read", "admin:content:write"],
    "support": ["admin:users:read", "admin:payments:read"],
}


def _seed_rbac() -> None:
    roles = sa.table(
        "roles", sa.column("id", UUID), sa.column("name", sa.String), sa.column("description", sa.String)
    )
    perms = sa.table(
        "permissions",
        sa.column("id", UUID),
        sa.column("code", sa.String),
        sa.column("description", sa.String),
    )
    role_perms = sa.table("role_permissions", sa.column("role_id", UUID), sa.column("permission_id", UUID))
    role_ids = {name: uuid.uuid4() for name in ROLES}
    perm_ids = {code: uuid.uuid4() for code in PERMISSIONS}
    op.bulk_insert(roles, [{"id": role_ids[n], "name": n, "description": d} for n, d in ROLES.items()])
    op.bulk_insert(perms, [{"id": perm_ids[c], "code": c, "description": d} for c, d in PERMISSIONS.items()])
    op.bulk_insert(
        role_perms,
        [
            {"role_id": role_ids[r], "permission_id": perm_ids[p]}
            for r, codes in ROLE_PERMISSIONS.items()
            for p in codes
        ],
    )


def downgrade() -> None:
    for table in (
        "audit_logs",
        "user_roles",
        "role_permissions",
        "permissions",
        "roles",
        "learning_goals",
        "user_preferences",
        "user_profiles",
        "auth_tokens",
        "auth_sessions",
        "oauth_accounts",
        "users",
    ):
        op.drop_table(table)
