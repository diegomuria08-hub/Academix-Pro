import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text, inspect
from app.db.database import engine


def migrate():
    print("Running migration v4 for University Cortes (30% / 30% / 40%) support...")
    with engine.connect() as conn:
        ins = inspect(engine)

        # 1. Update evaluations: add corte_number
        eval_cols = [c["name"] for c in ins.get_columns("evaluations")]
        if "corte_number" not in eval_cols:
            conn.execute(text("ALTER TABLE evaluations ADD COLUMN corte_number INT NOT NULL DEFAULT 1"))
            print("Added corte_number to evaluations")
        else:
            print("corte_number already exists in evaluations")

        # 2. Update academic_settings: add current_corte
        set_cols = [c["name"] for c in ins.get_columns("academic_settings")]
        if "current_corte" not in set_cols:
            conn.execute(text("ALTER TABLE academic_settings ADD COLUMN current_corte INT NOT NULL DEFAULT 1"))
            print("Added current_corte to academic_settings")
        else:
            print("current_corte already exists in academic_settings")

        conn.commit()
    print("Migration v4 completed successfully!")


if __name__ == "__main__":
    migrate()
