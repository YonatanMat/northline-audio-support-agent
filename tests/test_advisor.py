import json
import unittest
from unittest.mock import patch

import agent
import store


class ShoppingTests(unittest.TestCase):
    def setUp(self):
        self.db = store.connect(":memory:")
        self.addCleanup(self.db.close)
        store.seed(self.db)
        self.db.execute("INSERT INTO sessions VALUES ('shop',1)")

    def ask(self,question,key=None):
        return agent.run_turn(self.db,"shop",question,key)

    def test_tradeoff_budget_revision_and_reset(self):
        answer = self.ask("I need earbuds for an eight-hour flight, under $100. What fits?")
        self.assertEqual(answer["shopper"]["shown"],["soundcore P20i"])
        self.ask("Track NL-1043")
        changed = self.ask("Actually, make it under $25.")
        self.assertEqual(changed["shopper"]["hours"],8)
        self.assertIn("No in-stock option",changed["answer"])
        self.assertIn("$29.99",changed["answer"])
        self.assertNotIn("shopper",self.ask("Reset my preferences"))

    def test_price_math_and_clarification_use_customer_order(self):
        gap = self.ask("Compare the P20i and AirPods. How much extra would the Apple pair cost?")
        self.assertIn("$99.01",gap["answer"])
        self.assertIn("Which model",self.ask("Does it support aptX Lossless?")["answer"])
        final = self.ask("the second one")["answer"]
        self.assertIn("Apple AirPods 4",final)
        self.assertIn("verified aptx lossless",final)
        self.assertNotIn("P20i",final)

    def test_fit_and_runtime_basis(self):
        no_match = self.ask("Earbuds without silicone tips for an eight-hour flight under $150")
        self.assertIn("No in-stock option",no_match["answer"])
        changed = self.ask("Actually 25 hours including the case is fine.")
        self.assertEqual(changed["shopper"]["shown"],["Apple AirPods 4"])
        self.assertIn("30 hours including the case",changed["answer"])

    @patch("knowledge.post")
    def test_live_model_can_filter_unscripted_requests(self,post):
        args = {"kind":"earbuds","models":[],"budget":100,"strict":True,
                "hours":8,"colors":[],"fit":"any","runtime_basis":"single charge"}
        post.side_effect = [
            {"status":"completed","output":[{"type":"function_call","name":"match_products",
              "arguments":json.dumps(args),"call_id":"shortlist"}]},
            {"status":"completed","output":[{"type":"message","content":[
              {"type":"output_text","text":"P20i meets both requirements. [GEAR-02]"}]}]},
        ]
        result = self.ask("Something for my shift; I have a hundred to spend.","test")
        self.assertEqual(result["shopper"]["shown"],["soundcore P20i"])
        self.assertIn("[GEAR-02]",result["answer"])
        self.assertIn("10 hours",result["trace"][0]["result"]["assessment"])
