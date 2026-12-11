import sys
import os
import unittest
from types import SimpleNamespace

root_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.join(root_dir, "backend")
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.services.academic_service import calculate_subject_metrics


def make_eval(id, name, weight, corte, score):
    grade = SimpleNamespace(
        id=f"g-{id}",
        evaluation_id=id,
        score=score,
        notes="Nota registrada"
    ) if score is not None else None

    return SimpleNamespace(
        id=id,
        subject_id="sub-uni-1",
        name=name,
        description="Evaluación universitaria",
        eval_type="exam",
        weight_percent=weight,
        date=None,
        status="calificada" if score is not None else "pendiente",
        max_grade=20.0,
        lapso_number=1,
        corte_number=corte,
        grade=grade,
    )


class TestUniversityCortesLogic(unittest.TestCase):
    def test_university_three_cortes_weighted_definitiva(self):
        """
        Prueba de la regla de negocio universitaria (3 Cortes):
        - 1° Corte: 30%
        - 2° Corte: 30%
        - 3° Corte: 40%
        - Cada corte tiene sus evaluaciones que suman hasta 100% del corte.
        - La definitiva semestral es la suma ponderada: (C1 * 0.30) + (C2 * 0.30) + (C3 * 0.40).
        """
        # Corte 1 (30%): Parcial 1 (50% = 16) + Parcial 2 (50% = 18) -> 17.0/20 -> 5.10 pts
        ev1 = make_eval("e1", "Parcial 1 C1", 50.0, 1, 16.0)
        ev2 = make_eval("e2", "Parcial 2 C1", 50.0, 1, 18.0)

        # Corte 2 (30%): Taller (40% = 20) + Examen (60% = 15) -> 17.0/20 -> 5.10 pts
        ev3 = make_eval("e3", "Taller C2", 40.0, 2, 20.0)
        ev4 = make_eval("e4", "Examen C2", 60.0, 2, 15.0)

        # Corte 3 (40%): Proyecto Final (100% = 14) -> 14.0/20 -> 5.60 pts
        ev5 = make_eval("e5", "Proyecto C3", 100.0, 3, 14.0)

        mock_subject = SimpleNamespace(
            id="sub-uni-1",
            name="Ingeniería de Software",
            code="ING-401",
            color_hex="#00E5FF",
            credits=4,
            period_id="p-uni-1",
            passing_grade_override=None,
            max_grade_override=None,
            target_grade=15.0,
            is_archived=False,
            evaluations=[ev1, ev2, ev3, ev4, ev5],
        )

        subject_response, _, _, _, _ = calculate_subject_metrics(
            subject=mock_subject,
            default_passing=10.0,
            default_max=20.0,
            evaluation_mode="university",
            student_type="university",
            current_corte=3,
        )

        self.assertIsNotNone(subject_response.cortes_summary)
        self.assertEqual(len(subject_response.cortes_summary), 3)

        c1, c2, c3 = subject_response.cortes_summary
        self.assertEqual(c1["corte"], 1)
        self.assertEqual(c1["weight_percent"], 30.0)
        self.assertEqual(c1["accumulated_points"], 17.0)
        self.assertEqual(c1["weighted_points"], 5.1)
        self.assertTrue(c1["is_completed"])

        self.assertEqual(c2["corte"], 2)
        self.assertEqual(c2["weight_percent"], 30.0)
        self.assertEqual(c2["accumulated_points"], 17.0)
        self.assertEqual(c2["weighted_points"], 5.1)
        self.assertTrue(c2["is_completed"])

        self.assertEqual(c3["corte"], 3)
        self.assertEqual(c3["weight_percent"], 40.0)
        self.assertEqual(c3["accumulated_points"], 14.0)
        self.assertEqual(c3["weighted_points"], 5.6)
        self.assertTrue(c3["is_completed"])

        # Definitiva Semestral: 5.10 + 5.10 + 5.60 = 15.80 pts
        self.assertEqual(subject_response.semester_definitiva, 15.8)
        self.assertEqual(subject_response.semester_evaluated_percent, 100.0)

    def test_university_partial_corte_progress(self):
        """Verifica el cálculo parcial cuando solo el 1° Corte está evaluado."""
        ev1 = make_eval("e1", "Examen 1", 100.0, 1, 16.0)
        mock_subject = SimpleNamespace(
            id="sub-uni-2",
            name="Cálculo III",
            code="MAT-301",
            color_hex="#7C4DFF",
            credits=5,
            period_id="p-uni-1",
            passing_grade_override=None,
            max_grade_override=None,
            target_grade=15.0,
            is_archived=False,
            evaluations=[ev1],
        )

        subject_response, _, _, _, _ = calculate_subject_metrics(
            subject=mock_subject,
            default_passing=10.0,
            default_max=20.0,
            evaluation_mode="university",
            student_type="university",
            current_corte=1,
        )

        # Corte 1 = 16/20 -> 16 * 0.30 = 4.80 pts ponderados (30% del semestre)
        self.assertEqual(subject_response.accumulated_points, 16.0)
        self.assertEqual(subject_response.accumulated_percent, 100.0)
        self.assertEqual(subject_response.semester_definitiva, 4.8)
        self.assertEqual(subject_response.semester_evaluated_percent, 30.0)


if __name__ == "__main__":
    unittest.main()
