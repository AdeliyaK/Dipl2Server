"""initial schema: detections, vehicle_plates, detection_frames

Revision ID: 0001_initial
Revises:
Create Date: 2026-06-27

Първоначална схема по заданието. Създава трите основни таблици заедно с
ENUM типа за статуса и нужните индекси/външни ключове.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    detection_status = postgresql.ENUM(
        "PENDING", "PROCESSED", "FAILED", name="detection_status"
    )
    detection_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "detections",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tracker_id", sa.String(length=128), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("client_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_lat", sa.Float(), nullable=False),
        sa.Column("device_lon", sa.Float(), nullable=False),
        sa.Column("device_speed_kmh", sa.Float(), nullable=False),
        sa.Column("device_bearing_deg", sa.Float(), nullable=False),
        sa.Column("vehicle_speed_kmh", sa.Float(), nullable=True),
        sa.Column("vehicle_bearing_deg", sa.Float(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "PENDING", "PROCESSED", "FAILED",
                name="detection_status", create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_detections_tracker_id", "detections", ["tracker_id"])
    op.create_index("ix_detections_received_at", "detections", ["received_at"])
    op.create_index("ix_detections_status", "detections", ["status"])

    op.create_table(
        "vehicle_plates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("detection_id", sa.String(length=36), nullable=False),
        sa.Column("plate_text", sa.String(length=32), nullable=False),
        sa.Column("ocr_confidence", sa.Float(), nullable=False),
        sa.Column("plate_bbox", postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(
            ["detection_id"], ["detections.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_vehicle_plates_detection_id", "vehicle_plates", ["detection_id"]
    )

    op.create_table(
        "detection_frames",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("detection_id", sa.String(length=36), nullable=False),
        sa.Column("frame_path", sa.String(length=512), nullable=False),
        sa.Column("frame_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["detection_id"], ["detections.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_detection_frames_detection_id", "detection_frames", ["detection_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_detection_frames_detection_id", table_name="detection_frames")
    op.drop_table("detection_frames")
    op.drop_index("ix_vehicle_plates_detection_id", table_name="vehicle_plates")
    op.drop_table("vehicle_plates")
    op.drop_index("ix_detections_status", table_name="detections")
    op.drop_index("ix_detections_received_at", table_name="detections")
    op.drop_index("ix_detections_tracker_id", table_name="detections")
    op.drop_table("detections")
    postgresql.ENUM(name="detection_status").drop(op.get_bind(), checkfirst=True)
