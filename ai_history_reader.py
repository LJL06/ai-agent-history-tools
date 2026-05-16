import os
import sqlite3
import json
import re
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional
from collections import defaultdict


class AIHistoryReader:
    """读取各种AI平台的历史记录"""

    def __init__(self):
        self.platforms = {}
        self.results = {}

    def get_chrome_history_path(self) -> Optional[str]:
        """获取Chrome浏览器历史记录路径"""
        home = Path.home()
        if os.name == 'nt':
            path = home / 'AppData' / 'Local' / 'Google' / 'Chrome' / 'User Data' / 'Default' / 'History'
        elif os.name == 'darwin':
            path = home / 'Library' / 'Application Support' / 'Google' / 'Chrome' / 'Default' / 'History'
        else:
            path = home / '.config' / 'google-chrome' / 'Default' / 'History'
        return str(path) if path.exists() else None

    def get_edge_history_path(self) -> Optional[str]:
        """获取Edge浏览器历史记录路径"""
        home = Path.home()
        if os.name == 'nt':
            path = home / 'AppData' / 'Local' / 'Microsoft' / 'Edge' / 'User Data' / 'Default' / 'History'
        elif os.name == 'darwin':
            path = home / 'Library' / 'Application Support' / 'Microsoft Edge' / 'Default' / 'History'
        else:
            path = home / '.config' / 'microsoft-edge' / 'Default' / 'History'
        return str(path) if path.exists() else None

    def get_firefox_history_path(self) -> Optional[str]:
        """获取Firefox浏览器历史记录路径"""
        home = Path.home()
        if os.name == 'nt':
            path = home / 'AppData' / 'Roaming' / 'Mozilla' / 'Firefox' / 'Profiles'
        elif os.name == 'darwin':
            path = home / 'Library' / 'Application Support' / 'Firefox' / 'Profiles'
        else:
            path = home / '.mozilla' / 'firefox'

        if path.exists():
            for profile in path.glob('*'):
                history_db = profile / 'places.sqlite'
                if history_db.exists():
                    return str(history_db)
        return None

    def copy_db_file(self, db_path: str, suffix: str = '') -> str:
        """复制数据库文件以避免锁定"""
        import shutil
        import tempfile
        temp_path = os.path.join(tempfile.gettempdir(), f'history_{suffix}_{os.getpid()}.db')
        shutil.copy2(db_path, temp_path)
        return temp_path

    def query_chrome_history(self, db_path: str, search_terms: List[str]) -> List[Dict]:
        """查询Chrome/Edge历史记录"""
        temp_db = self.copy_db_file(db_path, 'chrome')

        try:
            conn = sqlite3.connect(temp_db)
            cursor = conn.cursor()

            query = """
                    SELECT url, title, visit_count, last_visit_time
                    FROM urls
                    WHERE title LIKE ? \
                       OR url LIKE ?
                    ORDER BY last_visit_time DESC LIMIT 200 \
                    """

            results = []
            for term in search_terms:
                cursor.execute(query, (f'%{term}%', f'%{term}%'))
                for row in cursor.fetchall():
                    results.append({
                        'url': row[0],
                        'title': row[1],
                        'visit_count': row[2],
                        'last_visit': self._convert_chrome_time(row[3]),
                        'last_visit_raw': row[3]
                    })

            conn.close()
            return results
        finally:
            if os.path.exists(temp_db):
                os.remove(temp_db)

    def query_firefox_history(self, db_path: str, search_terms: List[str]) -> List[Dict]:
        """查询Firefox历史记录"""
        temp_db = self.copy_db_file(db_path, 'firefox')

        try:
            conn = sqlite3.connect(temp_db)
            cursor = conn.cursor()

            query = """
                    SELECT p.url, p.title, p.visit_count, p.last_visit_date
                    FROM moz_places p
                    WHERE p.title LIKE ? \
                       OR p.url LIKE ?
                    ORDER BY p.last_visit_date DESC LIMIT 200 \
                    """

            results = []
            for term in search_terms:
                cursor.execute(query, (f'%{term}%', f'%{term}%'))
                for row in cursor.fetchall():
                    results.append({
                        'url': row[0],
                        'title': row[1],
                        'visit_count': row[2] if row[2] else 0,
                        'last_visit': self._convert_firefox_time(row[3]),
                        'last_visit_raw': row[3] if row[3] else 0
                    })

            conn.close()
            return results
        finally:
            if os.path.exists(temp_db):
                os.remove(temp_db)

    def _convert_chrome_time(self, chrome_time: int) -> str:
        """Chrome时间戳转换"""
        try:
            timestamp = (chrome_time / 1000000) - 11644473600
            return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
        except:
            return 'Unknown'

    def _convert_firefox_time(self, firefox_time: int) -> str:
        """Firefox时间戳转换"""
        try:
            if firefox_time:
                return datetime.fromtimestamp(firefox_time / 1000000).strftime('%Y-%m-%d %H:%M:%S')
            return 'Unknown'
        except:
            return 'Unknown'

    def detect_ai_platforms(self) -> Dict[str, str]:
        """检测可用的AI平台URL"""
        platforms = {
            'ChatGPT': ['chat.openai.com', 'chatgpt.com'],
            'Claude': ['claude.ai', 'claude.google.com'],
            'Gemini': ['gemini.google.com', 'bard.google.com'],
            '智谱清言': ['chatglm.cn', 'zhipuai.cn'],
            '文心一言': ['yiyan.baidu.com', 'wenxin.baidu.com'],
            '通义千问': ['tongyi.aliyun.com', 'qwen.ai'],
            'Kimi': ['kimi.moonshot.cn'],
            '豆包': ['doubao.com'],
            '讯飞星火': ['xinghuo.xfyun.cn'],
            'Perplexity': ['perplexity.ai'],
            'Copilot': ['copilot.microsoft.com'],
            'Mistral': ['chat.mistral.ai'],
        }

        detected = {}
        browser_paths = {
            'Chrome': self.get_chrome_history_path(),
            'Edge': self.get_edge_history_path(),
            'Firefox': self.get_firefox_history_path()
        }

        for browser, history_path in browser_paths.items():
            if history_path:
                detected[browser] = history_path

        return detected

    def read_all_history(self, platforms: Optional[List[str]] = None) -> Dict[str, List[Dict]]:
        """读取所有AI平台历史记录"""
        all_platforms = [
            'chat.openai.com', 'chatgpt.com',
            'claude.ai', 'claude.google.com',
            'gemini.google.com', 'bard.google.com',
            'chatglm.cn', 'zhipuai.cn',
            'yiyan.baidu.com', 'wenxin.baidu.com',
            'tongyi.aliyun.com', 'qwen.ai',
            'kimi.moonshot.cn',
            'doubao.com',
            'xinghuo.xfyun.cn',
            'perplexity.ai',
            'copilot.microsoft.com',
            'chat.mistral.ai'
        ]

        search_terms = platforms if platforms else all_platforms

        results = {}
        available_browsers = self.detect_ai_platforms()

        print(f"检测到以下浏览器: {', '.join(available_browsers.keys())}")
        print(f"搜索关键词: {len(search_terms)} 个\n")

        for browser, history_path in available_browsers.items():
            print(f"正在读取 {browser} 历史记录...")

            if browser == 'Firefox':
                browser_results = self.query_firefox_history(history_path, search_terms)
            else:
                browser_results = self.query_chrome_history(history_path, search_terms)

            if browser_results:
                results[browser] = browser_results
                print(f"  [OK] 找到 {len(browser_results)} 条记录")
            else:
                print(f"  - 未找到记录")

        return results

    def _extract_platform(self, url: str) -> str:
        """从URL中提取平台名称"""
        platform_map = {
            'chat.openai.com': 'ChatGPT',
            'chatgpt.com': 'ChatGPT',
            'claude.ai': 'Claude',
            'claude.google.com': 'Claude',
            'gemini.google.com': 'Gemini',
            'bard.google.com': 'Bard',
            'chatglm.cn': '智谱清言',
            'zhipuai.cn': '智谱AI',
            'yiyan.baidu.com': '文心一言',
            'wenxin.baidu.com': '文心一言',
            'tongyi.aliyun.com': '通义千问',
            'qwen.ai': '通义千问',
            'kimi.moonshot.cn': 'Kimi',
            'doubao.com': '豆包',
            'xinghuo.xfyun.cn': '讯飞星火',
            'perplexity.ai': 'Perplexity',
            'copilot.microsoft.com': 'Copilot',
            'chat.mistral.ai': 'Mistral'
        }

        for domain, name in platform_map.items():
            if domain in url:
                return name
        return '其他'

    def _extract_topic(self, title: str) -> str:
        """从标题中提取话题关键词"""
        if not title:
            return '无主题'

        # Common separators in page titles
        separators = [' - ', ' | ', ' — ', ' – ', ' · ']

        # AI platform names that commonly appear in titles
        platform_names = {
            'ChatGPT', 'Claude', 'Claude Code', 'Gemini', 'Bard',
            '文心一言', 'ERNIE Bot', '通义千问', 'Qwen', 'Kimi',
            '豆包', 'Doubao', '讯飞星火', 'Spark', '智谱清言',
            '智谱AI', 'ChatGLM', 'Perplexity', 'Copilot', 'Mistral',
            'DeepSeek',
        }
        # Non-topic indicators
        noise = {'新会话', 'New Chat', 'New chat', 'new chat',
                 'Conversation', '新对话', '未命名', 'Untitled'}

        # Try splitting by separators and pick the meaningful part
        for sep in separators:
            if sep in title:
                parts = [p.strip() for p in title.split(sep)]
                meaningful = [p for p in parts
                              if p and p not in platform_names
                              and p not in noise
                              and not any(n in p for n in noise)]
                if meaningful:
                    clean = ' · '.join(meaningful)
                    if len(clean) > 60:
                        clean = clean[:57] + '...'
                    return clean

        # No separator — remove known platform prefixes at the start
        clean = title.strip()
        for pn in sorted(platform_names, key=len, reverse=True):
            if clean.startswith(pn) and len(clean) > len(pn):
                rest = clean[len(pn):].strip()
                # Check if the rest starts with a separator-like char
                if rest and rest[0] in ' -—–|·':
                    clean = rest[1:].strip()
                    break

        if len(clean) > 60:
            clean = clean[:57] + '...'

        return clean if clean else '无主题'

    def export_to_json(self, results: Dict[str, List[Dict]], output_file: str):
        """导出结果到JSON文件（给AI用）"""
        export_results = {}
        for browser, records in results.items():
            export_results[browser] = []
            for record in records:
                export_record = record.copy()
                if 'last_visit_raw' in export_record:
                    del export_record['last_visit_raw']
                export_results[browser].append(export_record)

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(export_results, f, ensure_ascii=False, indent=2)
        print(f"[OK] JSON格式已保存到: {output_file}")

    def export_to_conversation_md(self, results: Dict[str, List[Dict]], output_file: str):
        """导出为可读Markdown，按日期和平台分类"""
        all_records = []
        for browser, records in results.items():
            for record in records:
                record['browser'] = browser
                all_records.append(record)

        all_records.sort(key=lambda x: x.get('last_visit_raw', 0), reverse=True)

        by_date = defaultdict(list)
        for record in all_records:
            date_str = record['last_visit'].split(' ')[0] if record['last_visit'] != 'Unknown' else 'Unknown'
            by_date[date_str].append(record)

        sorted_dates = sorted(by_date.keys(), reverse=True)

        weekdays_cn = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("# AI平台使用历史记录\n\n")
            f.write(f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                    f"　|　共 {len(all_records)} 条　|　覆盖 {len(sorted_dates)} 天\n\n")
            f.write("---\n\n")

            for date in sorted_dates:
                # Add weekday
                try:
                    dt = datetime.strptime(date, '%Y-%m-%d')
                    weekday = weekdays_cn[dt.weekday()]
                    f.write(f"## {date} （{weekday}）\n\n")
                except ValueError:
                    f.write(f"## {date}\n\n")

                by_platform = defaultdict(list)
                for record in by_date[date]:
                    platform = self._extract_platform(record['url'])
                    by_platform[platform].append(record)

                for platform, records in by_platform.items():
                    f.write(f"### {platform}\n\n")

                    for i, record in enumerate(records, 1):
                        topic = self._extract_topic(record['title'])
                        time_str = record['last_visit'] if record['last_visit'] != 'Unknown' else '??:??'
                        time_part = time_str.split(' ')[1][:5] if ' ' in time_str else time_str

                        f.write(f"{i}. **{time_part}** — {topic}\n")
                        f.write(f"   <{record['url']}>\n\n")

                f.write("---\n\n")

            # Statistics table
            f.write("## 统计\n\n")

            platform_count = defaultdict(int)
            for record in all_records:
                platform = self._extract_platform(record['url'])
                platform_count[platform] += 1

            f.write("| 平台 | 访问次数 |\n")
            f.write("|------|----------|\n")
            for platform, count in sorted(platform_count.items(), key=lambda x: x[1], reverse=True):
                f.write(f"| {platform} | {count} |\n")

            f.write("\n---\n\n")
            f.write("> **注意：** 浏览器历史只能记录访问过的页面链接和标题，不包含实际对话内容。\n")
            f.write("> 要查看完整对话，请点击对应链接访问平台。\n")
            f.write("> 如需查看 Agent（Claude Code 等）的实际对话内容，请运行 agent_history_reader.py。\n")

        print(f"[OK] Markdown已保存到: {output_file}")

    def print_results(self, results: Dict[str, List[Dict]]):
        """打印格式化结果"""
        print("\n" + "=" * 80)
        print("AI平台历史记录")
        print("=" * 80)

        total = 0
        for browser, records in results.items():
            print(f"\n[{browser}]")
            print("-" * 80)

            for i, record in enumerate(records[:10], 1):
                platform = self._extract_platform(record['url'])
                title = record['title'] if record['title'] else '(无标题)'
                if len(title) > 60:
                    title = title[:57] + '...'

                print(f"{i:2d}. [{platform}] {title}")
                print(f"    -> {record['url'][:70]}...")
                print(f"    访问: {record['visit_count']}次 | 最后: {record['last_visit']}")
                print()

            total += len(records)
            if len(records) > 10:
                print(f"  ... 还有 {len(records) - 10} 条记录\n")

        print("=" * 80)
        print(f"总计: {total} 条记录")


def main():
    """主函数"""
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print("=== AI平台历史记录读取工具 ===\n")

    reader = AIHistoryReader()

    print("步骤1: 检测可用的浏览器...")
    available = reader.detect_ai_platforms()

    if not available:
        print("[FAIL] 未找到任何支持浏览器的历史记录")
        print("请确保已安装 Chrome、Edge 或 Firefox 浏览器")
        return

    print("\n步骤2: 读取历史记录...")
    results = reader.read_all_history()

    if not results:
        print("\n[FAIL] 未找到AI平台历史记录")
        print("可能原因:")
        print("  - 尚未访问任何AI平台")
        print("  - 历史记录已被清除")
        print("  - 浏览器未正常关闭(数据库被锁定)")
        return

    reader.print_results(results)

    print("\n步骤3: 正在导出...")
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')
    os.makedirs(output_dir, exist_ok=True)

    reader.export_to_json(results, os.path.join(output_dir, f'ai_history_{timestamp}.json'))
    reader.export_to_conversation_md(results, os.path.join(output_dir, f'ai_history_{timestamp}.md'))

    print("\n[DONE] 导出完成！")
    print(f"  - 文件保存在: {output_dir}")


if __name__ == '__main__':
    main()