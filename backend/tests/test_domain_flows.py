"""关键业务链路断言：跨模块写入、状态机、幂等、冲突与回滚。

每个用例都从示例台账重新起步，断言的是业务台账里的实际记录内容，而不是状态码。
直接改台账的用例必须把修改放进写事务，否则改动不会落盘。
"""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import clause_classifier  # noqa: E402
from app.services import service_for  # noqa: E402
from app.store import store  # noqa: E402


class FlowTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["WORKBENCH_DB"] = str(Path(self.tmp.name) / "workbench.sqlite3")
        os.environ["TRIAGE_DB"] = str(Path(self.tmp.name) / "triage.sqlite3")
        store.__init__()
        self.store = store

    def tearDown(self):
        self.tmp.cleanup()

    def service(self, module):
        return service_for(module)

    def patch(self, module, field, value, **changes):
        """在写事务里直接改一条台账记录，返回改后的记录。"""
        with self.store.transact():
            entry = self.store.find_by(module, field, value)
            entry.update(changes)
            return dict(entry)


class ContractFlowTest(FlowTestCase):
    def test_restricted_party_needs_opinion_before_review(self):
        contract = self.service("contract")
        entry, message = contract.run_action(4, "提交审阅")
        self.assertIsNone(entry)
        self.assertIn("法务意见", message)

        opinion = self.service("opinion")
        created, problem = opinion.create_entry(
            {
                "意见编号": "OPIN-2026-0002",
                "合同编号": "CONT-2026-0004",
                "意见类型": "签约方风险",
                "意见内容": "签约方存在逾期交付记录，建议增加履约保证金与解除权",
                "出具人": "顾言",
            }
        )
        self.assertIsNotNone(created, problem)
        issued, message = opinion.run_action(created["id"], "出具意见")
        self.assertEqual(issued["status"], "已出具", message)
        self.assertTrue(issued["出具时间"])

        submitted, message = contract.run_action(4, "提交审阅")
        self.assertEqual(submitted["status"], "审阅中", message)

    def test_opinion_requires_open_risk_or_extra_review(self):
        opinion = self.service("opinion")
        created, problem = opinion.create_entry(
            {
                "意见编号": "OPIN-2026-0003",
                "合同编号": "CONT-2026-0001",
                "意见类型": "常规审阅",
                "意见内容": "合同条款齐备，建议按标准流程推进签署",
                "出具人": "顾言",
            }
        )
        self.assertIsNotNone(created, problem)
        entry, message = opinion.run_action(created["id"], "出具意见")
        self.assertIsNone(entry)
        self.assertIn("没有待确认的风险标注", message)

    def test_repeated_submit_is_idempotent(self):
        contract = self.service("contract")
        first, message = contract.run_action(1, "提交审阅")
        self.assertEqual(first["status"], "审阅中", message)
        before = len(self.store.rows("auditlog"))
        again, message = contract.run_action(1, "提交审阅")
        self.assertEqual(again["status"], "审阅中")
        self.assertIn("重复请求", message)
        self.assertEqual(len(self.store.rows("auditlog")), before)

    def test_signing_requires_every_clause_reviewed(self):
        contract = self.service("contract")
        entry, message = contract.run_action(2, "确认签署")
        self.assertIsNone(entry)
        self.assertIn("未完成复核", message)

    def test_signing_blocked_by_unconfirmed_high_risk(self):
        clause = self.service("clause")
        clause.run_action(2, "提交标注")
        review = self.service("review")
        review.run_action(1, "提交复核", {"复核结论": "保密义务"})
        clause.run_action(2, "完成复核")
        contract = self.service("contract")
        entry, message = contract.run_action(2, "确认签署")
        self.assertIsNone(entry)
        self.assertIn("高风险标注未确认", message)

    def test_blacklisting_party_pushes_contract_back_to_draft(self):
        party = self.service("party")
        entry, message = party.run_action(2, "拉黑签约方", {"拉黑原因": "连续逾期交付"})
        self.assertEqual(entry["status"], "已拉黑", message)
        contract = self.store.find_by("contract", "合同编号", "CONT-2026-0002")
        self.assertEqual(contract["status"], "草稿")
        self.assertTrue(contract["abnormal"])
        receipts = [
            row for row in self.store.rows("auditlog") if row["审阅动作"] == "签约方拉黑回退"
        ]
        self.assertEqual(len(receipts), 2)
        self.assertEqual(
            sorted(row["合同编号"] for row in receipts),
            ["CONT-2026-0002", "CONT-2026-0004"],
        )


class ClauseFlowTest(FlowTestCase):
    def test_annotation_writes_risk_and_keeps_classifier_result(self):
        clause = self.service("clause")
        entry, message = clause.run_action(2, "提交标注")
        self.assertEqual(entry["status"], "已标注", message)
        self.assertEqual(entry["建议类型"], "保密义务")
        self.assertGreater(entry["置信度"], 0)
        marks = self.store.find_all("risk", "条款编号", "CLAU-2026-0002")
        self.assertEqual(len(marks), 2)
        self.assertTrue(any(row["备注"] == "提交标注时自动生成" for row in marks))

    def test_low_confidence_clause_creates_review_ticket(self):
        clause = self.service("clause")
        values = {
            "条款编号": "CLAU-2026-0009",
            "合同编号": "CONT-2026-0002",
            "条款原文": "本协议未尽事宜由双方另行协商并签署补充协议",
            "所在位置": "第七章",
            "抽取人": "唐棠",
        }
        entry, problem = clause.create_entry(values)
        self.assertIsNotNone(entry, problem)
        self.assertEqual(entry["status"], "待标注")
        entry, message = clause.run_action(entry["id"], "提交标注")
        self.assertEqual(entry["status"], "已标注", message)
        self.assertEqual(entry["条款类型"], "待人工判定")
        tickets = self.store.find_all("review", "条款编号", "CLAU-2026-0009")
        self.assertEqual(len(tickets), 1)
        self.assertEqual(tickets[0]["status"], "待复核")

    def test_similar_clause_is_generated_for_known_wording(self):
        clause = self.service("clause")
        values = {
            "条款编号": "CLAU-2026-0010",
            "合同编号": "CONT-2026-0002",
            "条款原文": "任何一方逾期交付的应当按日支付合同总额万分之五的违约金",
            "所在位置": "第三章第三条",
            "抽取人": "唐棠",
        }
        entry, problem = clause.create_entry(values)
        self.assertIsNotNone(entry, problem)
        clause.run_action(entry["id"], "提交标注")
        generated = [
            row
            for row in self.store.find_all("similar", "条款编号", "CLAU-2026-0010")
            if row["备注"] == "提交标注时按相近样本自动生成"
        ]
        self.assertEqual(len(generated), 1)
        self.assertEqual(generated[0]["对比条款"], "CLAU-2026-0001")

    def test_clause_cannot_be_extracted_from_signed_contract(self):
        clause = self.service("clause")
        entry, problem = clause.create_entry(
            {
                "条款编号": "CLAU-2026-0011",
                "合同编号": "CONT-2026-0003",
                "条款原文": "双方对合作过程中知悉的技术资料负有保密义务",
                "抽取人": "唐棠",
            }
        )
        self.assertIsNone(entry)
        self.assertIn("审阅中", problem)

    def test_clause_type_must_come_from_enabled_template(self):
        clause = self.service("clause")
        entry, problem = clause.create_entry(
            {
                "条款编号": "CLAU-2026-0012",
                "合同编号": "CONT-2026-0002",
                "条款类型": "付款条件",
                "条款原文": "验收合格并收到发票后三十日内结清尾款",
                "抽取人": "唐棠",
            }
        )
        self.assertIsNone(entry)
        self.assertIn("已启用模板", problem)


class ReviewLoopTest(FlowTestCase):
    def test_review_conclusion_flows_back_into_samples(self):
        clause = self.service("clause")
        clause.run_action(2, "提交标注")
        review = self.service("review")
        ticket, message = review.run_action(1, "提交复核", {"复核结论": "保密义务"})
        self.assertEqual(ticket["status"], "已复核", message)
        samples = [
            row
            for row in self.store.rows("labelsample")
            if row["备注"].startswith("由复核单")
        ]
        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0]["标注结论"], "保密义务")

        from app.services.clause import feedback_samples

        corpus = clause_classifier.build_corpus(feedback_samples())
        self.assertIn(samples[0]["样本原文"], corpus)
        self.assertEqual(corpus[samples[0]["样本原文"]], "保密义务")

    def test_returned_review_pushes_clause_back_to_pending(self):
        clause = self.service("clause")
        clause.run_action(2, "提交标注")
        review = self.service("review")
        ticket, message = review.run_action(1, "退回复核", {"退回理由": "原文截断，需要重新抽取"})
        self.assertEqual(ticket["status"], "已退回", message)
        target = self.store.find_by("clause", "条款编号", "CLAU-2026-0002")
        self.assertEqual(target["status"], "待标注")

    def test_clause_completion_requires_reviewed_ticket(self):
        clause = self.service("clause")
        clause.run_action(2, "提交标注")
        entry, message = clause.run_action(2, "完成复核")
        self.assertIsNone(entry)
        self.assertIn("复核单", message)
        self.service("review").run_action(1, "提交复核", {"复核结论": "保密义务"})
        entry, message = clause.run_action(2, "完成复核")
        self.assertEqual(entry["status"], "已复核", message)


class RiskAndSimilarTest(FlowTestCase):
    def test_revision_writes_feedback_sample(self):
        risk = self.service("risk")
        entry, message = risk.run_action(2, "改判标注", {"风险等级": "中", "改判理由": "运价体系属于公开信息"})
        self.assertEqual(entry["status"], "已改判", message)
        self.assertEqual(entry["原风险等级"], "高")
        samples = [row for row in self.store.rows("labelsample") if "改判回流" in row["备注"]]
        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0]["标注结论"], "中")

    def test_revision_to_same_level_is_rejected(self):
        risk = self.service("risk")
        entry, message = risk.run_action(2, "改判标注", {"风险等级": "高"})
        self.assertIsNone(entry)
        self.assertIn("相同", message)

    def test_citation_requires_other_contract_and_reviewed_peer(self):
        similar = self.service("similar")
        entry, message = similar.run_action(1, "引用条款")
        self.assertIsNone(entry)
        self.assertIn("同一合同", message)
        entry, message = similar.run_action(2, "引用条款")
        self.assertEqual(entry["status"], "已引用", message)
        mark = self.store.find_by("risk", "标注编号", "RISK-2026-0002")
        self.assertIn("CLAU-2026-0003", mark["风险说明"])

    def test_citation_blocked_while_peer_not_reviewed(self):
        similar = self.service("similar")
        entry, problem = similar.create_entry(
            {
                "相似编号": "SIMI-2026-0003",
                "条款编号": "CLAU-2026-0001",
                "对比条款": "CLAU-2026-0002",
                "相似度": 0.4,
                "差异摘要": "类型不同",
            }
        )
        self.assertIsNotNone(entry, problem)
        blocked, message = similar.run_action(entry["id"], "引用条款")
        self.assertIsNone(blocked)
        self.assertIn("还没有完成复核", message)


class VersionAndChangeTest(FlowTestCase):
    def test_version_number_must_increase(self):
        version = self.service("version")
        entry, problem = version.create_entry(
            {
                "版本编号": "VERS-2026-0002",
                "合同编号": "CONT-2026-0003",
                "版本号": 1,
                "变更条款": "CLAU-2026-0003",
                "提交人": "沈悦",
            }
        )
        self.assertIsNone(entry)
        self.assertIn("最大版本号", problem)

    def test_change_effect_creates_next_version(self):
        change = self.service("changerec")
        change.run_action(1, "批准变更")
        entry, message = change.run_action(1, "确认生效")
        self.assertEqual(entry["status"], "已生效", message)
        created = self.store.find_by("version", "版本编号", "VERS-2026-0002")
        self.assertIsNotNone(created)
        self.assertEqual(created["合同编号"], "CONT-2026-0002")
        self.assertEqual(created["版本号"], 1)
        self.assertEqual(created["变更条款"], "CLAU-2026-0002")
        self.assertEqual(created["status"], "待比对")

    def test_version_confirmation_waits_for_open_risk(self):
        version = self.service("version")
        entry, problem = version.create_entry(
            {
                "版本编号": "VERS-2026-0003",
                "合同编号": "CONT-2026-0002",
                "版本号": 1,
                "变更条款": "CLAU-2026-0002",
                "提交人": "沈悦",
            }
        )
        self.assertIsNotNone(entry, problem)
        version.run_action(entry["id"], "执行比对")
        blocked, message = version.run_action(entry["id"], "确认版本")
        self.assertIsNone(blocked)
        self.assertIn("风险标注未确认", message)
        self.service("risk").run_action(2, "确认标注")
        confirmed, message = version.run_action(entry["id"], "确认版本")
        self.assertEqual(confirmed["status"], "已确认", message)


class ObligationAndDisputeTest(FlowTestCase):
    def test_breach_creates_dispute_and_settlement_restores_obligation(self):
        obligation = self.service("obligation")
        entry, message = obligation.run_action(
            1, "标记违约", {"违约说明": "季度报告连续两次未提交", "争议金额": 36000}
        )
        self.assertEqual(entry["status"], "已违约", message)
        dispute = self.store.find_by("dispute", "争议编号", "DISP-2026-0002")
        self.assertIsNotNone(dispute)
        self.assertEqual(dispute["来源义务编号"], "OBLI-2026-0001")

        dispute_service = self.service("dispute")
        dispute_service.run_action(dispute["id"], "接手处理")
        settled, message = dispute_service.run_action(
            dispute["id"], "登记和解", {"处理结论": "补交报告并延长服务期"}
        )
        self.assertEqual(settled["status"], "已和解", message)
        restored = self.store.find_by("obligation", "义务编号", "OBLI-2026-0001")
        self.assertEqual(restored["status"], "已履行")

    def test_confirmation_blocked_by_open_near_term(self):
        obligation = self.service("obligation")
        obligation.run_action(1, "开始履行")
        term = self.service("term")
        term.run_action(1, "开始履行")
        term.run_action(1, "标记临期")
        entry, message = obligation.run_action(1, "确认履行")
        self.assertIsNone(entry)
        self.assertIn("临期", message)


class TermAndReminderTest(FlowTestCase):
    def test_near_term_creates_reminder(self):
        term = self.service("term")
        term.run_action(1, "开始履行")
        entry, message = term.run_action(1, "标记临期")
        self.assertEqual(entry["status"], "临期", message)
        reminders = [
            row for row in self.store.rows("signremind") if row["提醒方式"] == "临期提醒"
        ]
        self.assertEqual(len(reminders), 1)
        self.assertEqual(reminders[0]["status"], "待发送")

    def test_term_dates_must_be_ordered(self):
        term = self.service("term")
        entry, problem = term.create_entry(
            {
                "期限编号": "TERM-2026-0002",
                "合同编号": "CONT-2026-0003",
                "履行事项": "备件更换",
                "开始日期": "2026-12-31",
                "到期日期": "2026-11-01",
                "责任人": "沈悦",
            }
        )
        self.assertIsNone(entry)
        self.assertIn("晚于开始日期", problem)

    def test_reminder_response_is_written_back_to_contract(self):
        remind = self.service("signremind")
        remind.run_action(1, "发送提醒")
        entry, message = remind.run_action(1, "登记响应", {"响应结论": "已确认签署安排"})
        self.assertEqual(entry["status"], "已响应", message)
        contract = self.store.find_by("contract", "合同编号", "CONT-2026-0003")
        self.assertEqual(contract["最近提醒响应"], "已确认签署安排")


class ArchiveAndMetricTest(FlowTestCase):
    def test_archive_waits_for_terms_and_disputes(self):
        archive = self.service("archive")
        entry, message = archive.run_action(1, "执行归档")
        self.assertIsNone(entry)
        self.assertIn("履行期限", message)

    def test_archive_blocked_by_open_dispute(self):
        term = self.service("term")
        term.run_action(1, "开始履行")
        term.run_action(1, "标记到期")
        archive = self.service("archive")
        entry, message = archive.run_action(1, "执行归档")
        self.assertIsNone(entry)
        self.assertIn("争议", message)

    def test_metric_statistics_use_live_risk_rows(self):
        metric = self.service("metric")
        entry, message = metric.run_action(1, "完成统计")
        self.assertEqual(entry["status"], "已统计", message)
        self.assertEqual(entry["统计样本数"], 2)
        self.assertEqual(entry["自动通过率"], 0.5)
        self.assertEqual(entry["改判率"], 0.0)

    def test_high_revision_rate_blocks_publication(self):
        metric = self.service("metric")
        metric.run_action(1, "完成统计")
        self.patch("metric", "指标编号", "METR-2026-0001", 改判率=0.6)
        self.patch("model", "版本编号", "MODE-2026-0001", status="已发布")
        blocked, message = metric.run_action(1, "发布指标")
        self.assertIsNone(blocked)
        self.assertIn("模型版本", message)


class TemplateAndRuleTest(FlowTestCase):
    def test_only_one_enabled_template_per_clause_type(self):
        template = self.service("template")
        entry, problem = template.create_entry(
            {
                "模板编号": "TEMP-2026-0009",
                "模板名称": "违约责任备用条款",
                "条款类型": "违约责任",
                "标准表述": "任何一方违约的应当承担合同总额百分之十的违约金",
                "维护人": "顾言",
            }
        )
        self.assertIsNotNone(entry, problem)
        blocked, message = template.run_action(entry["id"], "启用模板")
        self.assertIsNone(blocked)
        self.assertIn("已经有一个启用中的模板", message)

    def test_rule_replacement_requires_enabled_successor(self):
        rule = self.service("rule")
        entry, problem = rule.create_entry(
            {
                "规则编号": "RULE-2026-0002",
                "规则名称": "保密范围过宽",
                "触发条件": "运价|客户名单",
                "风险等级": "中",
                "维护人": "顾言",
            }
        )
        self.assertIsNotNone(entry, problem)
        blocked, message = rule.run_action(1, "替代规则", {"替代规则编号": "RULE-2026-0002"})
        self.assertIsNone(blocked)
        self.assertIn("已经启用", message)
        rule.run_action(entry["id"], "启用规则")
        replaced, message = rule.run_action(1, "替代规则", {"替代规则编号": "RULE-2026-0002"})
        self.assertEqual(replaced["status"], "已替代", message)
        self.assertEqual(replaced["替代规则编号"], "RULE-2026-0002")


class TransactionTest(FlowTestCase):
    def test_failed_action_rolls_back_cross_module_writes(self):
        clause = self.service("clause")
        self.patch("clause", "条款编号", "CLAU-2026-0002", 条款原文="")
        risk_before = len(self.store.rows("risk"))
        result, message = clause.run_action(2, "提交标注")
        self.assertIsNone(result)
        self.assertIn("条款原文为空", message)
        self.assertEqual(len(self.store.rows("risk")), risk_before)
        self.assertEqual(
            self.store.find_by("clause", "条款编号", "CLAU-2026-0002")["status"], "待标注"
        )

    def test_receipt_is_keyed_by_business_object(self):
        contract = self.service("contract")
        contract.run_action(1, "提交审阅")
        receipts = [
            row
            for row in self.store.rows("auditlog")
            if row["审阅动作"] == "合同提交审阅" and row["合同编号"] == "CONT-2026-0001"
        ]
        self.assertEqual(len(receipts), 1)
        self.assertTrue(receipts[0]["幂等键"])


if __name__ == "__main__":
    unittest.main()
