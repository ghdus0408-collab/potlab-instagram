import unittest
from datetime import datetime, timezone
from insights import collect, EXPECTED_USERNAME, Failure

NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)


def fake(path, **params):
    if path.endswith("/media"):
        return {"data": [dict(timestamp=f"2026-12-{day}T12:00:00+0000",
                              id=str(day), media_product_type="REELS" if day == 25 else "FEED")
                         for day in [26, 25, 22, 19, 18]]}
    if path.endswith("/insights"):
        if "views" in params["metric"]:
            raise Failure("HTTP 400 Meta 100")
        return {"data": [{"name": k, "values": [{"value": 0}]} for k in params["metric"].split(",")]}
    return {"username": EXPECTED_USERNAME}


class Test(unittest.TestCase):
    def test_windows(self):
        reel, feed = collect(NOW, True, fake)["posts"]
        self.assertEqual([reel["window_hours"], feed["window_hours"]], [24, 168])
        self.assertEqual(reel["ig_reels_avg_watch_time"], 0)
        self.assertNotIn("ig_reels_avg_watch_time", feed)

    def test_manual(self):
        posts = collect(NOW, False, fake)["posts"]
        self.assertEqual(len(posts), 5)
        self.assertEqual(posts[0]["views"], "HTTP 400 Meta 100")
        self.assertEqual(posts[0]["reach"], 0)

    def test_account(self):
        with self.assertRaises(Failure):
            collect(NOW, False, lambda *a, **kw: {"username": "other"})


if __name__ == "__main__":
    unittest.main()
