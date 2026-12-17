import unittest
from fastapi.testclient import TestClient
from app import app, repo, algorithms


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def login(self):
        response = self.client.post("/login", data={"username": "demo", "password": "flight-demo-2026"}, follow_redirects=False)
        self.assertEqual(response.status_code, 303)

    def test_authentication(self):
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/", follow_redirects=False).status_code, 303)
        self.assertEqual(self.client.get("/anomalies?run=true", follow_redirects=False).status_code, 303)
        self.login()
        self.assertEqual(self.client.get("/").status_code, 200)
        self.client.post("/logout")
        self.assertEqual(self.client.get("/", follow_redirects=False).status_code, 303)

    def test_all_pages_and_forms(self):
        self.login()
        for path in ["/", "/route", "/flights", "/segment", "/thresholds", "/bootstrap", "/similar", "/anomalies", "/static/style.css"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
        for path, marker in [
            ("/flights?flight_id=FLT0000001&benchmark=true", "FLT0000001"),
            ("/segment?left=1&right=10&run=true&benchmark=true", "Суммы во всех запросах совпали"),
            ("/bootstrap?airline=Delta&repeats=200&run=true", "Результат"),
            ("/similar?mode=airline&name=Lufthansa&run=true", "Профиль: Lufthansa"),
            ("/similar?mode=number&name=5026&run=true", "Профиль: 5026"),
            ("/anomalies?trees=25&run=true", "Результаты на подготовленных данных"),
        ]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(marker, response.text)
        try:
            response = self.client.post("/segment/update", data={"flight_id":"FLT0000001","duration":999})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(algorithms.range_query(1,1)["total"], 999)
        finally:
            self.client.post("/segment/reset")
        self.assertEqual(algorithms.range_query(1,1)["total"], int(repo.df.iloc[0].Flight_Duration_Min))
        self.assertIn("FRA", self.client.post("/route", data={"origin":"FRA","destination":"ORD"}).text)
        self.assertEqual(self.client.post("/path", data={"origin":"FRA","destination":"ORD","day":0,"time":"08:00"}).status_code, 200)

    def test_invalid_inputs(self):
        self.login()
        self.assertIn("Рейс не найден", self.client.get("/flights?flight_id=invalid").text)
        self.assertIn("Диапазон должен быть", self.client.get("/segment?left=20&right=10&run=true").text)
        self.assertIn("Допустимо", self.client.get("/bootstrap?run=true&repeats=1").text)
        self.assertIn("Неизвестный тип", self.client.get("/similar?run=true&mode=invalid").text)
        self.assertIn("Недопустимые параметры", self.client.get("/anomalies?run=true&trees=1").text)


if __name__ == "__main__":
    unittest.main()
