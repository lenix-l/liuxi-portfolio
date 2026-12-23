"""初始化演示数据：3 个部门、3 个用户、3 个文档库、若干文档。

用法：python -m app.seed
"""
from app.database import SessionLocal, init_db
from app.models import Department, DeptKbPermission, Document, KnowledgeBase, User


def seed() -> None:
    init_db()
    db = SessionLocal()
    try:
        if db.query(User).count() > 0:
            print("数据已存在，跳过初始化")
            return
        tech = Department(name="技术部")
        market = Department(name="市场部")
        hr = Department(name="人事部")
        db.add_all([tech, market, hr])
        db.flush()

        db.add_all(
            [
                User(username="alice", dept_id=tech.id),
                User(username="bob", dept_id=market.id),
                User(username="carol", dept_id=hr.id),
            ]
        )

        kb_tech = KnowledgeBase(name="技术文档库", dept_id=tech.id, tools="search_kb,summarize")
        kb_market = KnowledgeBase(name="市场资料库", dept_id=market.id, tools="search_kb")
        kb_hr = KnowledgeBase(name="人事制度库", dept_id=hr.id, tools="search_kb")
        db.add_all([kb_tech, kb_market, kb_hr])
        db.flush()

        # 仅技术部与市场部开通了文档库权限；人事部 carol 暂未授权，用于验证无权限短路
        db.add_all(
            [
                DeptKbPermission(dept_id=tech.id, kb_id=kb_tech.id),
                DeptKbPermission(dept_id=market.id, kb_id=kb_market.id),
            ]
        )

        db.add_all(
            [
                Document(
                    kb_id=kb_tech.id,
                    title="权限缓存设计说明",
                    content="权限校验结果缓存在 Redis，key 为 perm:user_kb:{userId}，TTL 600 秒；"
                    "缓存未命中时回源查询用户部门与部门文档库授权关系并回填。角色或部门调整后需主动删除缓存。",
                ),
                Document(
                    kb_id=kb_tech.id,
                    title="发布与回滚流程",
                    content="发布前需通过单元测试与代码评审；上线使用镜像 tag 部署，回滚时切换回上一个稳定 tag 并观察 10 分钟核心指标。",
                ),
                Document(
                    kb_id=kb_market.id,
                    title="市场活动预算申请流程",
                    content="市场活动预算需提前 5 个工作日在 OA 提交申请，注明活动目标、预计曝光量与费用明细，经部门负责人与财务审批后执行。",
                ),
                Document(
                    kb_id=kb_hr.id,
                    title="员工考勤制度",
                    content="员工每日 9:30 前打卡，迟到 30 分钟以内记一次迟到；请假需提前在系统提交并由直属上级审批。",
                ),
            ]
        )
        db.commit()
        print("演示数据初始化完成")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
