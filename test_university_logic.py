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
        Prueba de la regla de negocio universitaria (3 Cortes directos sobre 100%):
        - 1° Corte: hasta 30% (ej: 10% + 20% = 30%, máx 6.0 pts)
        - 2° Corte: hasta 30% (ej: 10% + 20% = 30%, máx 6.0 pts)
        - 3° Corte: hasta 40% (ej: 20% + 20% = 40%, máx 8.0 pts)
        - Definitiva semestral = suma de puntos ponderados (máx 20.0 pts).
        """
        # Corte 1 (30%): 10% con 16 (1.60) + 20% con 17 (3.40) -> 5.00 / 6.00 pts (16.67 / 20)
        ev1 = make_eval("e1", "Vectores", 10.0, 1, 16.0)
        ev2 = make_eval("e2", "Coulomb", 20.0, 1, 17.0)

        # Corte 2 (30%): 10% con 20 (2.00) + 20% con 15 (3.00) -> 5.00 / 6.00 pts (16.67 / 20)
        ev3 = make_eval("e3", "Potencial", 10.0, 2, 20.0)
        ev4 = make_eval("e4", "Parcial 2", 20.0, 2, 15.0)

        # Corte 3 (40%): 40% con 15 (6.00) -> 6.00 / 8.00 pts (15.00 / 20)
        ev5 = make_eval("e5", "Proyecto C3", 40.0, 3, 15.0)

        mock_subject = SimpleNamespace(
            id="sub-uni-1",
            name="Física 2",
            code="FIS-201",
            color_hex="#00E5FF",
            credits=4,
            period_id="p-uni-1",
            passing_grade_override=None,
            max_grade_override=None,
            target_grade=15.0,
            is_archived=False,
            evaluations=[ev1, ev2, ev3, ev4, ev5],
        )

        subject_response, _, curr_avg, _, is_passed = calculate_subject_metrics(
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
        self.assertEqual(c1["weighted_points"], 5.0)
        self.assertEqual(c1["grade"], 16.67)
        self.assertTrue(c1["is_completed"])

        self.assertEqual(c2["corte"], 2)
        self.assertEqual(c2["weight_percent"], 30.0)
        self.assertEqual(c2["weighted_points"], 5.0)
        self.assertEqual(c2["grade"], 16.67)
        self.assertTrue(c2["is_completed"])

        self.assertEqual(c3["corte"], 3)
        self.assertEqual(c3["weight_percent"], 40.0)
        self.assertEqual(c3["weighted_points"], 6.0)
        self.assertEqual(c3["grade"], 15.0)
        self.assertTrue(c3["is_completed"])

        # Definitiva Semestral: 5.00 + 5.00 + 6.00 = 16.00 pts (100% evaluado)
        self.assertEqual(subject_response.semester_definitiva, 16.0)
        self.assertEqual(subject_response.semester_evaluated_percent, 100.0)
        self.assertEqual(curr_avg, 16.0)
        self.assertTrue(is_passed)

    def test_university_two_cortes_without_third(self):
        """Verifica el cálculo con Corte 1 (30%) y Corte 2 (30%) sin 3er Corte aún (60% evaluado)."""
        ev1 = make_eval("e1", "Cuestionario", 10.0, 1, 20.0)
        ev2 = make_eval("e2", "Inglés", 20.0, 1, 20.0)
        ev3 = make_eval("e3", "Cuestionario 2", 10.0, 2, 20.0)
        ev4 = make_eval("e4", "Eval 2 C2", 20.0, 2, 20.0)

        mock_subject = SimpleNamespace(
            id="sub-uni-2",
            name="Inglés",
            code="ING-101",
            color_hex="#7C4DFF",
            credits=2,
            period_id="p-uni-1",
            passing_grade_override=None,
            max_grade_override=None,
            target_grade=15.0,
            is_archived=False,
            evaluations=[ev1, ev2, ev3, ev4],
        )

        subject_response, _, curr_avg, _, is_passed = calculate_subject_metrics(
            subject=mock_subject,
            default_passing=10.0,
            default_max=20.0,
            evaluation_mode="university",
            student_type="university",
            current_corte=2,
        )

        self.assertEqual(subject_response.accumulated_points, 12.0)
        self.assertEqual(subject_response.accumulated_percent, 60.0)
        self.assertEqual(subject_response.semester_definitiva, 12.0)
        self.assertEqual(subject_response.semester_evaluated_percent, 60.0)
        self.assertEqual(curr_avg, 20.0)
        self.assertTrue(is_passed)


if __name__ == "__main__":
    unittest.main()
