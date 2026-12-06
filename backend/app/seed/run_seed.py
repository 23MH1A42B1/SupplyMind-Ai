from app.core.database import Base, SessionLocal, engine, is_pgvector_available
from app.seed.demo_seed import seed_demo_data


def main() -> None:
    if engine.dialect.name == "postgresql":
        pgv = is_pgvector_available()
        print(f"PostgreSQL pgvector enabled: {pgv}")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        result = seed_demo_data(db, force_reseed=False)
        print("Seed result:", result)
    finally:
        db.close()


if __name__ == "__main__":
    main()
