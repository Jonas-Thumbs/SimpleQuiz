import unittest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool

from backend.main import app
from backend.database import get_session


class TestQuizDuplication(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool
        )

        SQLModel.metadata.create_all(self.engine)

        def get_test_session():
            with Session(self.engine) as session:
                yield session

        app.dependency_overrides[get_session] = get_test_session
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()
        SQLModel.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_duplicate_quiz(self):
        quiz_response = self.client.post(
            "/quizzes/",
            json={
                "title": "Test Quiz",
                "description": "A quiz for testing"
            }
        )

        quiz_id = quiz_response.json()["id"]

        question_response = self.client.post(
            "/questions/",
            json={
                "quiz_id": quiz_id,
                "question_text": "What is 2 + 2?",
                "question_type": "multiple_choice",
                "question_order": 1,
                "points": 2
            }
        )

        question_id = question_response.json()["id"]

        self.client.post(
            "/answers/",
            json={
                "question_id": question_id,
                "answer_text": "4",
                "is_correct": True,
                "answer_order": 1
            }
        )

        self.client.post(
            "/answers/",
            json={
                "question_id": question_id,
                "answer_text": "5",
                "is_correct": False,
                "answer_order": 2
            }
        )

        response = self.client.post(
            f"/quizzes/{quiz_id}/duplicate"
        )

        self.assertEqual(response.status_code, 200)

        copied_quiz = response.json()
        copied_quiz_id = copied_quiz["id"]

        self.assertNotEqual(copied_quiz_id, quiz_id)
        self.assertEqual(copied_quiz["title"], "Test Quiz (Copy)")
        self.assertEqual(
            copied_quiz["description"],
            "A quiz for testing"
        )

        questions_response = self.client.get(
            f"/quizzes/{copied_quiz_id}/questions/"
        )

        self.assertEqual(questions_response.status_code, 200)
        self.assertEqual(len(questions_response.json()), 1)

        copied_question = questions_response.json()[0]

        self.assertNotEqual(copied_question["id"], question_id)
        self.assertEqual(
            copied_question["question_text"],
            "What is 2 + 2?"
        )
        self.assertEqual(
            copied_question["question_type"],
            "multiple_choice"
        )
        self.assertEqual(copied_question["question_order"], 1)
        self.assertEqual(copied_question["points"], 2)

        answers_response = self.client.get(
            f"/questions/{copied_question['id']}/answers/"
        )

        self.assertEqual(answers_response.status_code, 200)
        self.assertEqual(len(answers_response.json()), 2)

        copied_answers = answers_response.json()

        self.assertEqual(copied_answers[0]["answer_text"], "4")
        self.assertTrue(copied_answers[0]["is_correct"])
        self.assertEqual(copied_answers[0]["answer_order"], 1)

        self.assertEqual(copied_answers[1]["answer_text"], "5")
        self.assertFalse(copied_answers[1]["is_correct"])
        self.assertEqual(copied_answers[1]["answer_order"], 2)

    def test_duplicate_nonexistent_quiz(self):
        response = self.client.post(
            "/quizzes/999999/duplicate"
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Quiz not found")