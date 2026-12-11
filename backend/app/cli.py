from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.database import Base, get_engine, get_session_factory
from app.core.security import hash_password
from app.models.auth import User
from app.services.audit_service import record_audit


def create_admin_user(
    username: str,
    display_name: str,
    password: str,
) -> User:
    username = username.strip()
    display_name = display_name.strip()
    if not username:
        raise ValueError("用户名不能为空")
    if not display_name:
        raise ValueError("显示名不能为空")
    if len(password) < 6:
        raise ValueError("密码长度不能少于 6 位")

    # Ensure tables exist when invoked cleanly before or after migrations
    Base.metadata.create_all(bind=get_engine())

    session_factory = get_session_factory()
    with session_factory() as db:
        existing = db.scalar(select(User).where(User.username == username))
        if existing is not None:
            raise ValueError(f"用户名 '{username}' 已存在，请勿重复创建")

        user = User(
            username=username,
            display_name=display_name,
            role="admin",
            password_hash=hash_password(password),
            token_version=1,
            is_active=True,
        )
        db.add(user)
        db.flush()

        record_audit(
            db,
            user=user,
            action="create_admin_cli",
            entity_type="user",
            entity_id=user.id,
            summary=f"通过终端 CLI 创建系统管理员账号 {display_name} ({username})",
            changes={"username": username, "role": "admin"},
        )
        db.commit()
        db.refresh(user)
        return user


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="房租管理系统命令行工具",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_admin = sub.add_parser("create-admin", help="创建系统管理员账号")
    p_admin.add_argument("--username", required=True, help="登录用户名（如 admin）")
    p_admin.add_argument("--display-name", required=True, help="显示名称（如 管理员）")
    p_admin.add_argument(
        "--password",
        default=None,
        help="登录密码（不传则交互式安全输入）",
    )

    args = parser.parse_args(argv)

    if args.command == "create-admin":
        password = args.password
        if password is None:
            password = getpass.getpass("请输入管理员密码 (至少 6 位): ")
            confirm = getpass.getpass("请再次输入密码确认: ")
            if password != confirm:
                print("错误：两次输入的密码不一致", file=sys.stderr)
                return 1
        try:
            user = create_admin_user(args.username, args.display_name, password)
        except ValueError as exc:
            print(f"错误：{exc}", file=sys.stderr)
            return 1
        print(f"已创建系统管理员: id={user.id}, username={user.username}, display_name={user.display_name}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
