#!/usr/bin/env python3
"""
cliProxyAPI 与 sub2api 账号文件双向转换工具

支持三个子命令:
- auto: 智能检测格式并自动转换（推荐）
- cpa2sub: 将多个 cliProxyAPI 单文件转换为 sub2api 格式
- sub2cpa: 将 sub2api 格式文件拆分为多个 cliProxyAPI 单文件
"""

import argparse
import fnmatch
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ============== 时间转换工具 ==============

def iso_to_unix(iso_str: str) -> int | None:
    """将 ISO 时间字符串转换为 Unix 时间戳"""
    if not iso_str:
        return None
    try:
        # 处理多种 ISO 格式
        for fmt in [
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S.%f%z",
            "%Y-%m-%dT%H:%M:%S.%fZ",
        ]:
            try:
                dt = datetime.strptime(iso_str, fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return int(dt.timestamp())
            except ValueError:
                continue
        return None
    except Exception:
        return None


def unix_to_iso(unix_ts: int | float | None) -> str:
    """将 Unix 时间戳转换为 ISO 时间字符串"""
    if unix_ts is None:
        return ""
    try:
        dt = datetime.fromtimestamp(unix_ts, tz=timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return ""


# ============== 字段映射定义 ==============

# cliProxyAPI 中需要映射到 sub2api credentials 的字段
CPA_TO_CREDENTIALS_MAPPING = {
    "access_token": "access_token",
    "id_token": "id_token",
    "refresh_token": "refresh_token",
    "account_id": "chatgpt_account_id",
    "email": "email",
}

# cliProxyAPI 中需要特殊处理的字段（不直接映射）
CPA_SPECIAL_FIELDS = {"expired"}  # 需要时间转换

# cliProxyAPI 中应放入 extra 的字段
CPA_TO_EXTRA_FIELDS = {
    "password", "source", "type", "disabled", "mailbox", "mail_provider",
    "health_status", "backup_written", "cpa_sync_status", "created_at",
    "last_cpa_sync_at", "last_cpa_sync_error", "last_probe_at",
    "last_probe_detail", "last_probe_result", "last_probe_status_code",
    "last_refresh",
}


# ============== 转换函数 ==============

def cpa_to_sub2api(
    cpa_data: dict[str, Any],
    name: str,
    platform: str = "openai",
    account_type: str = "oauth",
    concurrency: int = 3,
    priority: int = 50,
) -> dict[str, Any]:
    """将单个 cliProxyAPI 账户转换为 sub2api 格式"""
    credentials: dict[str, Any] = {}
    extra: dict[str, Any] = {}

    # 映射 credentials 字段
    for cpa_key, sub_key in CPA_TO_CREDENTIALS_MAPPING.items():
        if cpa_key in cpa_data and cpa_data[cpa_key]:
            credentials[sub_key] = cpa_data[cpa_key]

    # 特殊处理 expired -> expires_at（时间转换）
    if "expired" in cpa_data and cpa_data["expired"]:
        expires_at = iso_to_unix(cpa_data["expired"])
        if expires_at:
            credentials["expires_at"] = expires_at

    # 其余字段放入 extra
    for key, value in cpa_data.items():
        if key in CPA_TO_CREDENTIALS_MAPPING:
            continue
        if key in CPA_SPECIAL_FIELDS:
            continue
        # 所有其他字段放入 extra
        if value is not None and value != "":
            extra[key] = value

    return {
        "name": name,
        "platform": platform,
        "type": account_type,
        "credentials": credentials,
        "extra": extra,
        "concurrency": concurrency,
        "priority": priority,
        "rate_multiplier": 1,
        "auto_pause_on_expired": True,
    }


def sub2api_to_cpa(account: dict[str, Any]) -> dict[str, Any]:
    """将单个 sub2api 账户转换为 cliProxyAPI 格式"""
    cpa_data: dict[str, Any] = {}
    credentials = account.get("credentials", {})
    extra = account.get("extra", {})

    # 反向映射 credentials 字段
    reverse_mapping = {v: k for k, v in CPA_TO_CREDENTIALS_MAPPING.items()}
    for sub_key, cpa_key in reverse_mapping.items():
        if sub_key in credentials:
            cpa_data[cpa_key] = credentials[sub_key]

    # 特殊处理 expires_at -> expired（时间转换）
    if "expires_at" in credentials:
        cpa_data["expired"] = unix_to_iso(credentials["expires_at"])

    # 展开 extra 字段到顶层
    for key, value in extra.items():
        if key not in cpa_data:  # 不覆盖已有字段
            cpa_data[key] = value

    return cpa_data


# ============== 文件扫描工具 ==============

def scan_cpa_files(
    input_dir: Path,
    include_patterns: list[str] | None = None,
    exclude_patterns: list[str] | None = None,
    recursive: bool = False,
) -> list[Path]:
    """扫描 cliProxyAPI JSON 文件"""
    if include_patterns is None:
        include_patterns = ["*.json"]

    files: list[Path] = []
    if recursive:
        all_files = input_dir.rglob("*")
    else:
        all_files = input_dir.glob("*")

    for f in all_files:
        if not f.is_file():
            continue

        name = f.name

        # 检查是否匹配 include 模式
        matched = any(fnmatch.fnmatch(name, pat) for pat in include_patterns)
        if not matched:
            continue

        # 检查是否匹配 exclude 模式
        if exclude_patterns:
            excluded = any(fnmatch.fnmatch(name, pat) for pat in exclude_patterns)
            if excluded:
                continue

        files.append(f)

    return sorted(files)


def extract_name_from_file(
    file_path: Path,
    cpa_data: dict[str, Any],
    name_source: str,
    index: int,
) -> str:
    """根据 name_source 提取账户名称"""
    if name_source == "email":
        return cpa_data.get("email", f"account_{index}")
    elif name_source == "filename":
        return file_path.stem
    elif name_source == "index":
        return f"account_{index}"
    else:
        return cpa_data.get("email", f"account_{index}")


def sanitize_filename(name: str) -> str:
    """清理文件名中的非法字符"""
    invalid_chars = '<>:"/\\|?*'
    for c in invalid_chars:
        name = name.replace(c, "_")
    return name


# ============== 格式检测 ==============

def detect_format(input_path: Path) -> tuple[str, str]:
    """
    检测输入路径的格式类型

    Returns:
        (format_type, description)
        format_type: "cpa_dir" | "cpa_single" | "sub2api" | "unknown"
    """
    if input_path.is_dir():
        # 文件夹 -> cliProxyAPI 多文件格式
        json_files = list(input_path.glob("*.json"))
        if json_files:
            return "cpa_dir", f"cliProxyAPI 文件夹（包含 {len(json_files)} 个 JSON 文件）"
        return "unknown", "文件夹中未找到 JSON 文件"

    if not input_path.is_file():
        return "unknown", "路径不存在或无法访问"

    if input_path.suffix.lower() != ".json":
        return "unknown", f"不支持的文件类型: {input_path.suffix}"

    # 读取 JSON 文件内容进行分析
    try:
        with open(input_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        return "unknown", f"JSON 解析失败: {e}"
    except Exception as e:
        return "unknown", f"读取文件失败: {e}"

    if not isinstance(data, dict):
        return "unknown", "JSON 顶层不是对象"

    # 检测 sub2api 格式：顶层包含 "accounts" 键（数组）
    if "accounts" in data and isinstance(data.get("accounts"), list):
        account_count = len(data["accounts"])
        return "sub2api", f"sub2api 格式文件（包含 {account_count} 个账户）"

    # 检测单个 cliProxyAPI 文件：包含 access_token 或 refresh_token
    if "access_token" in data or "refresh_token" in data:
        email = data.get("email", "未知")
        return "cpa_single", f"单个 cliProxyAPI 文件（邮箱: {email}）"

    return "unknown", "无法识别的 JSON 格式（缺少 accounts 键或 access_token/refresh_token 字段）"


# ============== 子命令实现 ==============

def cmd_cpa2sub(args: argparse.Namespace) -> int:
    """cpa2sub 子命令：将多个 cliProxyAPI 文件转换为 sub2api 格式"""
    input_dir = Path(args.input_dir)
    if not input_dir.exists():
        print(f"错误：输入目录不存在: {input_dir}", file=sys.stderr)
        return 1
    if not input_dir.is_dir():
        print(f"错误：输入路径不是目录: {input_dir}", file=sys.stderr)
        return 1

    # 解析 include/exclude 模式
    include_patterns = args.include.split(",") if args.include else None
    exclude_patterns = args.exclude.split(",") if args.exclude else None

    # 扫描文件
    files = scan_cpa_files(input_dir, include_patterns, exclude_patterns, args.recursive)
    if not files:
        print("警告：未找到匹配的 JSON 文件", file=sys.stderr)
        return 0

    print(f"找到 {len(files)} 个文件待处理...")

    accounts: list[dict[str, Any]] = []
    success_count = 0
    error_count = 0

    for idx, file_path in enumerate(files, start=1):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                cpa_data = json.load(f)

            name = extract_name_from_file(file_path, cpa_data, args.name_source, idx)
            account = cpa_to_sub2api(
                cpa_data,
                name=name,
                platform=args.platform,
                account_type=args.account_type,
                concurrency=args.concurrency,
                priority=args.priority,
            )
            accounts.append(account)
            success_count += 1
            print(f"  [{idx}/{len(files)}] 转换成功: {file_path.name}")
        except json.JSONDecodeError as e:
            error_count += 1
            print(f"  [{idx}/{len(files)}] JSON 解析失败: {file_path.name} - {e}", file=sys.stderr)
        except Exception as e:
            error_count += 1
            print(f"  [{idx}/{len(files)}] 处理失败: {file_path.name} - {e}", file=sys.stderr)

    # 生成输出
    output_data = {
        "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "proxies": [],
        "accounts": accounts,
    }

    output_path = Path(args.output)
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        print(f"\n输出文件: {output_path}")
    except Exception as e:
        print(f"错误：写入输出文件失败: {e}", file=sys.stderr)
        return 1

    print(f"\n统计: 成功 {success_count}, 失败 {error_count}, 总计 {len(files)}")
    return 0 if error_count == 0 else 1


def cmd_sub2cpa(args: argparse.Namespace) -> int:
    """sub2cpa 子命令：将 sub2api 文件拆分为多个 cliProxyAPI 文件"""
    input_file = Path(args.input_file)
    if not input_file.exists():
        print(f"错误：输入文件不存在: {input_file}", file=sys.stderr)
        return 1
    if not input_file.is_file():
        print(f"错误：输入路径不是文件: {input_file}", file=sys.stderr)
        return 1

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 读取 sub2api 文件
    try:
        with open(input_file, "r", encoding="utf-8") as f:
            sub2api_data = json.load(f)
    except json.JSONDecodeError as e:
        print(f"错误：JSON 解析失败: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"错误：读取文件失败: {e}", file=sys.stderr)
        return 1

    accounts = sub2api_data.get("accounts", [])
    if not accounts:
        print("警告：未找到任何账户", file=sys.stderr)
        return 0

    print(f"找到 {len(accounts)} 个账户待处理...")

    success_count = 0
    skip_count = 0
    error_count = 0

    for idx, account in enumerate(accounts, start=1):
        account_type = account.get("type", "")
        account_name = account.get("name", f"account_{idx}")

        # 仅处理 oauth 类型
        if account_type != "oauth":
            skip_count += 1
            print(f"  [{idx}/{len(accounts)}] 跳过 (type={account_type}): {account_name}", file=sys.stderr)
            continue

        try:
            cpa_data = sub2api_to_cpa(account)

            # 确定输出文件名
            if args.name_source == "email":
                email = cpa_data.get("email", "")
                if email:
                    filename = sanitize_filename(email) + ".json"
                else:
                    filename = f"account_{idx}.json"
            else:  # name
                filename = sanitize_filename(account_name) + ".json"

            output_path = output_dir / filename

            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(cpa_data, f, ensure_ascii=False)

            success_count += 1
            print(f"  [{idx}/{len(accounts)}] 转换成功: {filename}")
        except Exception as e:
            error_count += 1
            print(f"  [{idx}/{len(accounts)}] 处理失败: {account_name} - {e}", file=sys.stderr)

    print(f"\n输出目录: {output_dir}")
    print(f"\n统计: 成功 {success_count}, 跳过 {skip_count}, 失败 {error_count}, 总计 {len(accounts)}")
    return 0 if error_count == 0 else 1


def process_single_auto(input_path: Path, output: str | None, concurrency: int, priority: int) -> int:
    """处理单个路径的自动转换，返回 0 表示成功，1 表示失败"""
    if not input_path.exists():
        print(f"错误：输入路径不存在: {input_path}", file=sys.stderr)
        return 1

    print("=" * 50)
    print("  智能格式识别转换")
    print("=" * 50)
    print(f"输入: {input_path}")
    print()

    # 检测格式
    format_type, description = detect_format(input_path)
    print(f"检测到格式: {description}")

    if format_type == "unknown":
        print(f"\n错误：{description}", file=sys.stderr)
        print("\n支持的格式：", file=sys.stderr)
        print("  - 文件夹：包含 cliProxyAPI 单文件的目录", file=sys.stderr)
        print("  - sub2api JSON 文件：顶层包含 \"accounts\" 数组", file=sys.stderr)
        print("  - 单个 cliProxyAPI JSON 文件：包含 access_token 或 refresh_token", file=sys.stderr)
        return 1

    print()

    # 根据格式类型执行对应转换
    if format_type == "cpa_dir":
        # 文件夹 -> cpa2sub
        print("正在转换为 sub2api 格式...")
        print()

        # 确定输出路径（输出到文件夹同级目录，而非内部）
        if output:
            output_path = Path(output)
        else:
            output_path = input_path.parent / "sub2api_accounts_import.json"

        # 构建参数并调用 cpa2sub
        cpa_args = argparse.Namespace(
            input_dir=str(input_path),
            output=str(output_path),
            include="*.json",
            exclude=f"sub2api_accounts_import.json,sub2api_accounts*.json",
            recursive=False,
            platform="openai",
            account_type="oauth",
            concurrency=concurrency,
            priority=priority,
            name_source="email",
        )
        return cmd_cpa2sub(cpa_args)

    elif format_type == "cpa_single":
        # 单个 cliProxyAPI 文件 -> 包装后转换为 sub2api
        print("正在转换为 sub2api 格式...")
        print()

        # 读取单个文件
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                cpa_data = json.load(f)
        except Exception as e:
            print(f"错误：读取文件失败: {e}", file=sys.stderr)
            return 1

        # 确定输出路径
        if output:
            output_path = Path(output)
        else:
            output_path = input_path.parent / "sub2api_accounts_import.json"

        # 转换
        name = cpa_data.get("email", input_path.stem)
        account = cpa_to_sub2api(
            cpa_data,
            name=name,
            platform="openai",
            account_type="oauth",
            concurrency=concurrency,
            priority=priority,
        )

        output_data = {
            "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "proxies": [],
            "accounts": [account],
        }

        try:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(output_data, f, ensure_ascii=False, indent=2)
            print(f"  [1/1] 转换成功: {input_path.name}")
            print(f"\n输出文件: {output_path}")
            print(f"\n统计: 成功 1, 失败 0, 总计 1")
            return 0
        except Exception as e:
            print(f"错误：写入输出文件失败: {e}", file=sys.stderr)
            return 1

    elif format_type == "sub2api":
        # sub2api 文件 -> sub2cpa
        print("正在转换为 cliProxyAPI 格式...")
        print()

        # 确定输出目录
        if output:
            output_dir = Path(output)
        else:
            output_dir = input_path.parent / "cpa_output"

        # 构建参数并调用 sub2cpa
        sub_args = argparse.Namespace(
            input_file=str(input_path),
            output_dir=str(output_dir),
            name_source="email",
        )
        return cmd_sub2cpa(sub_args)

    return 1


def cmd_auto(args: argparse.Namespace) -> int:
    """auto 子命令：智能检测格式并自动转换，支持多个输入路径"""
    input_paths = args.input_paths
    output = args.output

    # 如果有多个输入且指定了 -o，给出警告
    if len(input_paths) > 1 and output:
        print("警告：多输入模式下 -o 参数将被忽略，每个输入使用默认输出路径", file=sys.stderr)
        print()
        output = None

    success_count = 0
    fail_count = 0
    total_count = len(input_paths)

    for idx, path_str in enumerate(input_paths, start=1):
        input_path = Path(path_str)

        if total_count > 1:
            print()
            print("#" * 60)
            print(f"# 处理输入 [{idx}/{total_count}]")
            print("#" * 60)

        result = process_single_auto(input_path, output, args.concurrency, args.priority)

        if result == 0:
            success_count += 1
        else:
            fail_count += 1

    # 多输入时显示汇总
    if total_count > 1:
        print()
        print("=" * 60)
        print("  批量处理汇总")
        print("=" * 60)
        print(f"  总计: {total_count} 个输入")
        print(f"  成功: {success_count} 个")
        print(f"  失败: {fail_count} 个")
        print("=" * 60)

    return 0 if fail_count == 0 else 1


# ============== 主程序 ==============

def main() -> int:
    parser = argparse.ArgumentParser(
        description="cliProxyAPI 与 sub2api 账号文件双向转换工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # cpa2sub 子命令
    parser_cpa2sub = subparsers.add_parser(
        "cpa2sub",
        help="将多个 cliProxyAPI 单文件转换为 sub2api 格式",
    )
    parser_cpa2sub.add_argument(
        "input_dir",
        help="包含 cliProxyAPI JSON 文件的输入目录",
    )
    parser_cpa2sub.add_argument(
        "-o", "--output",
        default="sub2api_accounts.json",
        help="输出文件路径 (默认: sub2api_accounts.json)",
    )
    parser_cpa2sub.add_argument(
        "--include",
        default="*.json",
        help="文件名通配模式，逗号分隔 (默认: *.json)",
    )
    parser_cpa2sub.add_argument(
        "--exclude",
        help="排除文件名通配模式，逗号分隔",
    )
    parser_cpa2sub.add_argument(
        "-r", "--recursive",
        action="store_true",
        help="递归扫描子目录",
    )
    parser_cpa2sub.add_argument(
        "--platform",
        default="openai",
        help="平台标识 (默认: openai)",
    )
    parser_cpa2sub.add_argument(
        "--account-type",
        default="oauth",
        help="账户类型 (默认: oauth)",
    )
    parser_cpa2sub.add_argument(
        "--concurrency",
        type=int,
        default=3,
        help="并发数 (默认: 3)",
    )
    parser_cpa2sub.add_argument(
        "--priority",
        type=int,
        default=50,
        help="优先级 (默认: 50)",
    )
    parser_cpa2sub.add_argument(
        "--name-source",
        choices=["email", "filename", "index"],
        default="email",
        help="账户名称来源 (默认: email)",
    )
    parser_cpa2sub.set_defaults(func=cmd_cpa2sub)

    # sub2cpa 子命令
    parser_sub2cpa = subparsers.add_parser(
        "sub2cpa",
        help="将 sub2api 格式文件拆分为多个 cliProxyAPI 单文件",
    )
    parser_sub2cpa.add_argument(
        "input_file",
        help="sub2api 格式的输入 JSON 文件",
    )
    parser_sub2cpa.add_argument(
        "-o", "--output-dir",
        default="cpa_accounts",
        help="输出目录 (默认: cpa_accounts)",
    )
    parser_sub2cpa.add_argument(
        "--name-source",
        choices=["email", "name"],
        default="email",
        help="输出文件名来源 (默认: email)",
    )
    parser_sub2cpa.set_defaults(func=cmd_sub2cpa)

    # auto 子命令
    parser_auto = subparsers.add_parser(
        "auto",
        help="智能检测格式并自动转换（支持多个输入）",
    )
    parser_auto.add_argument(
        "input_paths",
        nargs="+",
        help="一个或多个输入文件/文件夹路径",
    )
    parser_auto.add_argument(
        "-o", "--output",
        help="输出路径（文件或目录，根据转换方向自动处理）",
    )
    parser_auto.add_argument(
        "--concurrency",
        type=int,
        default=3,
        help="并发数 (默认: 3)",
    )
    parser_auto.add_argument(
        "--priority",
        type=int,
        default=50,
        help="优先级 (默认: 50)",
    )
    parser_auto.set_defaults(func=cmd_auto)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
