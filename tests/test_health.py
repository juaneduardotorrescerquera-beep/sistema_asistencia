import unittest
from unittest.mock import Mock

from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from app.main import health


class HealthTests(unittest.TestCase):
    def test_health_reports_database_connection(self):
        db = Mock()

        self.assertEqual(health(db), {"status": "ok", "database": "ok"})
        db.execute.assert_called_once()

    def test_health_reports_unavailable_database(self):
        db = Mock()
        db.execute.side_effect = OperationalError("SELECT 1", {}, Exception())

        with self.assertRaises(HTTPException) as error:
            health(db)

        self.assertEqual(error.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
