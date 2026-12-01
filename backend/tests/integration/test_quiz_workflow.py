import unittest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine, select
from sqlalchemy.pool import StaticPool

from backend.main import app
from backend.database import get_session
from backend.models import QuizAttempt, StudentAnswer


class TestQuizWorkflowIntegration(unittest.TestCase):

    def setUp(self):
        # A real SQLite database that lives only in memory, so every test starts empty
        # and never touches database.db.
        # StaticPool and check_same_thread=False make the test and the app share one
        # in-memory database. Without them, the app would get its own empty one.
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        SQLModel.metadata.create_all(self.engine)

        def get_test_session():
            # "yield" hands the session to the app and closes it when the request ends.
            with Session(self.engine) as session:
                yield session

        # The only thing replaced: the real app now uses the test database.
        app.dependency_overrides[get_session] = get_test_session
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()
        SQLModel.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_take_and_grade_quiz_is_stored_and_readable(self):
        # Setup: a student and a quiz with two questions, each with one right and one wrong option.
        student_id = self.client.post(
            "/students/",
            json={"name": "Integration Student", "email": "integration@example.com"},
        ).json()["id"]
        quiz_id = self.client.post(
            "/quizzes/",
            json={"title": "Integration Quiz", "description": "Workflow test"},
        ).json()["id"]

        # right and wrong map a question's ID to the ID of its right or wrong answer,
        # so the workflow below can pick a specific answer for each question.
        question_ids, right, wrong = [], {}, {}
        for order in (1, 2):
            question_id = self.client.post(
                "/questions/",
                json={
                    "quiz_id": quiz_id,
                    "question_text": f"Question {order}",
                    "question_type": "multiple_choice",
                    "question_order": order,
                    "points": 1,
                },
            ).json()["id"]
            question_ids.append(question_id)
            wrong[question_id] = self.client.post(
                "/answers/",
                json={"question_id": question_id, "answer_text": "Wrong",
                      "is_correct": False, "answer_order": 1},
            ).json()["id"]
            right[question_id] = self.client.post(
                "/answers/",
                json={"question_id": question_id, "answer_text": "Right",
                      "is_correct": True, "answer_order": 2},
            ).json()["id"]

        # Workflow: the student answers the first question correctly and the second wrongly.
        attempt_id = self.client.post(
            f"/quizzes/{quiz_id}/attempts", json={"student_id": student_id}
        ).json()["attempt_id"]
        self.client.put(
            f"/attempts/{attempt_id}/answers/{question_ids[0]}",
            json={"answer_id": right[question_ids[0]]},
        )
        self.client.put(
            f"/attempts/{attempt_id}/answers/{question_ids[1]}",
            json={"answer_id": wrong[question_ids[1]]},
        )
        result = self.client.post(f"/attempts/{attempt_id}/submit").json()

        # Check 1, API layer: the grading result.
        self.assertEqual(result["score"], 1)
        self.assertEqual(result["total_points"], 2)
        self.assertEqual(result["status"], "submitted")
        self.assertEqual(len(result["results"]), 2)
        self.assertTrue(result["results"][0]["is_correct"])
        self.assertFalse(result["results"][1]["is_correct"])

        # Check 2, database layer: this opens its own session and reads the tables
        # directly, bypassing the API. It proves the data was really stored, not just
        # that the endpoint said so.
        with Session(self.engine) as session:
            stored = session.get(QuizAttempt, attempt_id)
            self.assertEqual(stored.status, "submitted")
            self.assertEqual(stored.score, 1)
            saved_rows = session.exec(
                select(StudentAnswer).where(StudentAnswer.attempt_id == attempt_id)
            ).all()
            self.assertEqual(len(saved_rows), 2)

        # Check 3, API layer again: reading the attempt back returns the stored result,
        # and the student-facing data never reveals which answers are correct.
        reread = self.client.get(f"/attempts/{attempt_id}").json()
        self.assertEqual(reread["status"], "submitted")
        self.assertEqual(reread["score"], 1)
        for question in reread["quiz"]["questions"]:
            for answer in question["answers"]:
                self.assertNotIn("is_correct", answer)