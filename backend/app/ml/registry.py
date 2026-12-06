from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import joblib
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.intelligence import ModelRegistry


def save_model_artifact(
    db: Session,
    model_name: str,
    algorithm: str,
    artifact_obj: Any,
    metrics: dict[str, Any],
    feature_importance: dict[str, float],
    dataset_version: str,
) -> ModelRegistry:
    settings = get_settings()
    artifacts_dir = Path(settings.ML_ARTIFACTS_DIR)
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    existing_count = db.query(ModelRegistry).filter(ModelRegistry.model_name == model_name).count()
    version = f"v{existing_count + 1}.0"
    filename = f"{model_name}_{version}.joblib"
    artifact_path = artifacts_dir / filename
    joblib.dump(artifact_obj, artifact_path)

    # Mark previous versions inactive
    db.query(ModelRegistry).filter(
        ModelRegistry.model_name == model_name,
        ModelRegistry.is_active == True,  # noqa: E712
    ).update({"is_active": False})

    entry = ModelRegistry(
        model_name=model_name,
        algorithm=algorithm,
        version=version,
        training_status="trained",
        dataset_version=dataset_version,
        artifact_path=str(artifact_path),
        metrics=metrics,
        feature_importance=feature_importance,
        trained_at=datetime.now(timezone.utc),
        is_active=True,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def load_active_model(db: Session, model_name: str) -> tuple[Optional[ModelRegistry], Optional[Any]]:
    entry = (
        db.query(ModelRegistry)
        .filter(
            ModelRegistry.model_name == model_name,
            ModelRegistry.is_active == True,  # noqa: E712
            ModelRegistry.training_status == "trained",
        )
        .order_by(ModelRegistry.trained_at.desc())
        .first()
    )
    if not entry or not entry.artifact_path:
        return None, None
    path = Path(entry.artifact_path)
    if not path.exists():
        return None, None
    return entry, joblib.load(path)


def list_model_statuses(db: Session) -> list[dict[str, Any]]:
    rows = db.query(ModelRegistry).filter(ModelRegistry.is_active == True).all()  # noqa: E712
    return [
        {
            "id": r.id,
            "model_name": r.model_name,
            "algorithm": r.algorithm,
            "version": r.version,
            "training_status": r.training_status,
            "dataset_version": r.dataset_version,
            "metrics": r.metrics,
            "feature_importance": r.feature_importance,
            "trained_at": r.trained_at.isoformat() if r.trained_at else None,
        }
        for r in rows
    ]
