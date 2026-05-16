import os
import json
import sqlite3
import shutil
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional
from collections import defaultdict


class AgentHistoryReader:
    """读取AI Coding Agent的会话历史"""

    def __init__(self):
        self.platforms = {}
        self.results = {}

    def find_claude_code_history(self) -> Optional[str]:
        """查找Claude Code数据目录"""
        claude_dir = Path.home() / '.claude'
        if claude_dir.exists():
            return str(claude_dir)
        return None

    def find_cursor_history(self) -> Optional[str]:
        """查找Cursor历史记录"""
        home = Path.home()
        locations = []

        if os.name == 'nt':
            base = home / 'AppData' / 'Roaming' / 'Cursor' / 'User' / 'globalStorage'
            locations.extend([
                base / 'cursor-history.db',
                home / '.cursor' / 'history.db',
            ])
        elif os.name == 'darwin':
            base = home / 'Library' / 'Application Support' / 'Cursor' / 'User' / 'globalStorage'
            locations.extend([
                base / 'cursor-history.db',
                home / '.cursor' / 'history.db',
            ])
        else:
            base = home / '.config' / 'Cursor' / 'User' / 'globalStorage'
            locations.extend([
                base / 'cursor-history.db',
                home / '.cursor' / 'history.db',
            ])

        for loc in locations:
            if loc.exists():
                return str(loc)

        return None

    def find_copilot_history(self) -> Optional[str]:
        """查找Copilot/GitHub Copilot历史记录"""
        home = Path.home()

        if os.name == 'nt':
            base = home / 'AppData' / 'Roaming' / 'Code' / 'User' / 'globalStorage'
        elif os.name == 'darwin':
            base = home / 'Library' / 'Application Support' / 'Code' / 'User' / 'globalStorage'
        else:
            base = home / '.config' / 'Code' / 'User' / 'globalStorage'

        copilot_path = base / 'github.copilot-chat' / 'data'
        if copilot_path.exists():
            return str(copilot_path)

        history_db = base / 'cursor-history.db'
        if history_db.exists():
            return str(history_db)

        return None

    def find_windsurf_history(self) -> Optional[str]:
        """查找Windsurf历史记录"""
        home = Path.home()

        if os.name == 'nt':
            base = home / 'AppData' / 'Roaming' / '.windsurf' / 'configstore'
        elif os.name == 'darwin':
            base = home / 'Library' / 'Application Support' / '.windsurf' / 'configstore'
        else:
            base = home / '.config' / '.windsurf' / 'configstore'

        if base.exists():
            return str(base)

        return None

    def find_ollama_history(self) -> Optional[str]:
        """查找Ollama历史记录"""
        ollama_dir = Path.home() / '.ollama'
        if ollama_dir.exists():
            return str(ollama_dir)
        return None

    def read_claude_code_sessions(self, claude_dir: str) -> List[Dict]:
        """读取Claude Code会话 — 解析history.jsonl和projects下的完整对话"""
        sessions = []
        base = Path(claude_dir)

        # 1. 读取 history.jsonl — 所有用户提问的索引
        history_file = base / 'history.jsonl'
        history_by_session = defaultdict(list)
        if history_file.exists():
            with open(history_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                        sid = entry.get('sessionId', '')
                        history_by_session[sid].append(entry)
                    except json.JSONDecodeError:
                        continue

        # 2. 扫描 projects 目录下的会话jsonl文件
        projects_dir = base / 'projects'
        session_files = {}
        if projects_dir.exists():
            for proj_dir in projects_dir.iterdir():
                if proj_dir.is_dir():
                    for jf in proj_dir.glob('*.jsonl'):
                        session_files[jf.stem] = jf

        # 3. 合并：以history为主，project文件补充完整对话
        all_sids = set(history_by_session.keys()) | set(session_files.keys())

        for sid in all_sids:
            prompts = history_by_session.get(sid, [])
            jf = session_files.get(sid)

            # 时间戳
            ts = ''
            if prompts:
                ts_ms = prompts[0].get('timestamp', 0)
                try:
                    ts = datetime.fromtimestamp(ts_ms / 1000).strftime('%Y-%m-%d %H:%M:%S')
                except Exception:
                    ts = str(ts_ms)

            # 解析完整对话
            messages = []
            if jf:
                messages = self._parse_claude_jsonl(jf)

            project = ''
            if prompts:
                project = prompts[0].get('project', '')

            sessions.append({
                'sessionId': sid,
                'file': str(jf) if jf else 'history.jsonl',
                'timestamp': ts,
                'project': project,
                'messages': messages,
                'history_prompts': prompts,
            })

        sessions.sort(key=lambda x: x['timestamp'], reverse=True)
        return sessions

    def _parse_claude_jsonl(self, file_path: Path) -> List[Dict]:
        """解析Claude Code的jsonl会话文件，提取用户/AI/思考/工具消息"""
        messages = []
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    etype = entry.get('type', '')
                    ts = entry.get('timestamp', '')

                    # 用户消息
                    if etype == 'user' and 'message' in entry:
                        msg = entry['message']
                        if msg.get('role') == 'user':
                            texts = []
                            for block in (msg.get('content') or []):
                                if isinstance(block, dict) and block.get('type') == 'text':
                                    t = block.get('text', '').strip()
                                    if t and not t.startswith('<ide_') and not t.startswith('<system-'):
                                        texts.append(t)
                            if texts:
                                messages.append({'role': 'user', 'text': '\n\n'.join(texts), 'timestamp': ts})

                    # AI回复
                    if 'message' in entry:
                        msg = entry['message']
                        if msg.get('role') == 'assistant' and msg.get('type') == 'message':
                            for block in (msg.get('content') or []):
                                if not isinstance(block, dict):
                                    continue
                                bt = block.get('type', '')
                                if bt == 'text':
                                    messages.append({'role': 'assistant', 'text': block.get('text', ''),
                                                     'timestamp': ts})
                                elif bt == 'thinking':
                                    messages.append({'role': 'thinking', 'text': block.get('thinking', ''),
                                                     'timestamp': ts})
                                elif bt == 'tool_use':
                                    inp = block.get('input', {})
                                    desc = inp.get('description', '') if isinstance(inp, dict) else ''
                                    messages.append({'role': 'tool_use', 'name': block.get('name', ''),
                                                     'description': desc, 'timestamp': ts})

                    # 工具结果
                    if etype == 'user' and 'message' in entry:
                        msg = entry['message']
                        if msg.get('role') == 'user':
                            for block in (msg.get('content') or []):
                                if isinstance(block, dict) and block.get('type') == 'tool_result':
                                    content = block.get('content', '')
                                    if isinstance(content, str) and len(content) > 300:
                                        content = content[:300] + '...'
                                    messages.append({
                                        'role': 'tool_result',
                                        'text': str(content),
                                        'is_error': block.get('is_error', False),
                                        'timestamp': ts,
                                    })
        except Exception:
            pass

        return messages

    def read_cursor_history(self, db_path: str) -> List[Dict]:
        """读取Cursor历史记录"""
        sessions = []

        if db_path.endswith('.db'):
            temp_db = self._copy_db_file(db_path, 'cursor')

            try:
                conn = sqlite3.connect(temp_db)
                cursor = conn.cursor()

                cursor.execute("""
                               SELECT name, sql
                               FROM sqlite_master
                               WHERE type ='table' AND name LIKE '%history%'
                               """)
                tables = cursor.fetchall()

                for table_name, _ in tables:
                    try:
                        cursor.execute(f"SELECT * FROM {table_name} LIMIT 100")
                        columns = [desc[0] for desc in cursor.description]

                        for row in cursor.fetchall():
                            session = dict(zip(columns, row))
                            session['source'] = 'cursor'
                            sessions.append(session)
                    except:
                        continue

                conn.close()
            finally:
                if os.path.exists(temp_db):
                    os.remove(temp_db)

        return sessions

    def read_windsurf_history(self, config_path: str) -> List[Dict]:
        """读取Windsurf历史记录"""
        sessions = []

        config_dir = Path(config_path)

        history_files = [
            config_dir / 'history.json',
            config_dir / 'conversations.json',
            config_dir / 'sessions.json',
        ]

        for file_path in history_files:
            if file_path.exists():
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)

                    if isinstance(data, list):
                        for item in data:
                            item['source'] = 'windsurf'
                            item['file'] = str(file_path)
                            sessions.append(item)
                    elif isinstance(data, dict):
                        data['source'] = 'windsurf'
                        data['file'] = str(file_path)
                        sessions.append(data)
                except:
                    pass

        for json_file in config_dir.rglob('*conversation*.json'):
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        for item in data:
                            item['source'] = 'windsurf'
                            sessions.append(item)
            except:
                continue

        return sessions

    def _copy_db_file(self, db_path: str, suffix: str) -> str:
        """复制数据库文件"""
        import tempfile
        temp_path = os.path.join(tempfile.gettempdir(), f'agent_history_{suffix}_{os.getpid()}.db')
        shutil.copy2(db_path, temp_path)
        return temp_path

    def detect_agents(self) -> Dict[str, Optional[str]]:
        """检测已安装的AI Agent"""
        agents = {
            'Claude Code': self.find_claude_code_history(),
            'Cursor': self.find_cursor_history(),
            'Copilot': self.find_copilot_history(),
            'Windsurf': self.find_windsurf_history(),
            'Ollama': self.find_ollama_history(),
        }

        return {k: v for k, v in agents.items() if v}

    def read_all_agent_history(self) -> Dict[str, List[Dict]]:
        """读取所有Agent历史"""
        results = {}
        detected_agents = self.detect_agents()

        print(f"检测到以下AI Agent: {', '.join(detected_agents.keys())}\n")

        for agent_name, storage_path in detected_agents.items():
            print(f"正在读取 {agent_name} 历史...")

            try:
                if agent_name == 'Claude Code':
                    results[agent_name] = self.read_claude_code_sessions(storage_path)
                elif agent_name == 'Cursor':
                    results[agent_name] = self.read_cursor_history(storage_path)
                elif agent_name == 'Windsurf':
                    results[agent_name] = self.read_windsurf_history(storage_path)
                else:
                    results[agent_name] = []

                count = len(results[agent_name])
                if count > 0:
                    print(f"  [OK] 找到 {count} 条记录")
                else:
                    print(f"  - 未找到记录(可能需要先使用Agent工具)")

            except Exception as e:
                print(f"  [ERR] 读取失败: {str(e)}")
                results[agent_name] = []

        return results

    def extract_conversation_text(self, session: Dict) -> str:
        """将会话消息格式化为可读的Markdown对话"""
        text_parts = []

        messages = session.get('messages', [])
        has_user_msg = any(m.get('role') == 'user' for m in messages)

        # 如果messages中没有用户消息，从history_prompts补充
        if not has_user_msg:
            prompts = session.get('history_prompts', [])
            for p in prompts:
                display = p.get('display', '').strip()
                if display:
                    text_parts.append(f'**你：** {display}')
                    text_parts.append('')

        if messages:
            for msg in messages:
                role = msg.get('role', '')

                if role == 'user':
                    text_parts.append(f'**你：** {msg["text"]}')
                    text_parts.append('')
                elif role == 'assistant':
                    text = msg.get('text', '').strip()
                    if text:
                        text_parts.append(f'**AI：** {text}')
                        text_parts.append('')
                elif role == 'thinking':
                    thinking = msg.get('text', '').strip()
                    if thinking:
                        if len(thinking) > 200:
                            thinking = thinking[:200] + '...'
                        text_parts.append(f'> *思考：{thinking}*')
                        text_parts.append('')
                elif role == 'tool_use':
                    desc = msg.get('description', '') or ''
                    text_parts.append(f'> `[调用]` **{msg.get("name", "")}** {desc}')
                    text_parts.append('')
                elif role == 'tool_result':
                    text = msg.get('text', '')
                    if msg.get('is_error'):
                        text_parts.append(f'> `[错误]` {text}')
                    else:
                        text_parts.append(f'> `[结果]` {text[:200]}')
                    text_parts.append('')
        else:
            # 没有messages，纯粹从history_prompts生成
            prompts = session.get('history_prompts', [])
            for p in prompts:
                display = p.get('display', '').strip()
                if display:
                    text_parts.append(f'**你：** {display}')
                    text_parts.append('')

        return '\n'.join(text_parts[:60])

    def _extract_session_title(self, session: Dict) -> str:
        """提取会话标题"""
        # 新格式：从messages中取第一条用户消息
        messages = session.get('messages', [])
        for msg in messages:
            if msg.get('role') == 'user':
                title = msg.get('text', '').strip()
                if title:
                    if len(title) > 80:
                        title = title[:77] + '...'
                    return title

        # 从history_prompts取
        prompts = session.get('history_prompts', [])
        if prompts:
            title = prompts[0].get('display', '').strip()
            if title:
                if len(title) > 80:
                    title = title[:77] + '...'
                return title

        # 兼容旧格式
        data = session.get('data', {})
        if isinstance(data, dict):
            for key in ('title', 'topic', 'summary', 'name', 'label'):
                if data.get(key):
                    title = str(data[key]).strip()
                    if len(title) > 80:
                        title = title[:77] + '...'
                    return title

        # Fallback: 文件名
        file_path = session.get('file', '')
        if file_path:
            stem = Path(file_path).stem
            if stem and len(stem) > 5:
                return stem

        return '未命名会话'

    def _parse_timestamp(self, ts_str: str) -> datetime:
        """解析时间戳字符串为datetime对象"""
        if not ts_str or ts_str == '':
            return datetime.min

        formats = [
            '%Y-%m-%d %H:%M:%S',
            '%Y-%m-%dT%H:%M:%S',
            '%Y-%m-%dT%H:%M:%S.%fZ',
            '%Y-%m-%dT%H:%M:%S.%f',
            '%Y-%m-%d',
        ]

        for fmt in formats:
            try:
                return datetime.strptime(ts_str, fmt)
            except:
                continue

        try:
            ts_float = float(ts_str)
            if ts_float > 1000000000000:
                ts_float /= 1000
            return datetime.fromtimestamp(ts_float)
        except:
            return datetime.min

    def export_to_json(self, results: Dict[str, List[Dict]], output_file: str):
        """导出结果到JSON文件（给AI用）"""
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"[OK] JSON格式已保存到: {output_file}")

    def export_to_conversation_md(self, results: Dict[str, List[Dict]], output_file: str):
        """导出为可读Markdown，按日期和Agent分类，对话以自然格式呈现"""
        all_sessions = []
        for agent_name, sessions in results.items():
            for session in sessions:
                session['agent_name'] = agent_name
                all_sessions.append(session)

        all_sessions.sort(key=lambda x: self._parse_timestamp(x.get('timestamp', '')), reverse=True)

        by_date = defaultdict(list)
        for session in all_sessions:
            ts = session.get('timestamp', '')
            dt = self._parse_timestamp(ts)
            if dt == datetime.min:
                date_str = '未知日期'
            else:
                date_str = dt.strftime('%Y-%m-%d')
            by_date[date_str].append(session)

        sorted_dates = sorted(by_date.keys(), reverse=True)
        if '未知日期' in sorted_dates:
            sorted_dates.remove('未知日期')
            sorted_dates.append('未知日期')

        weekdays_cn = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("# AI Coding Agent 会话历史\n\n")
            f.write(f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                    f"　|　共 {len(all_sessions)} 个会话\n\n")
            f.write("---\n\n")

            for date in sorted_dates:
                try:
                    dt = datetime.strptime(date, '%Y-%m-%d')
                    weekday = weekdays_cn[dt.weekday()]
                    f.write(f"## {date} （{weekday}）\n\n")
                except ValueError:
                    f.write(f"## {date}\n\n")

                by_agent = defaultdict(list)
                for session in by_date[date]:
                    by_agent[session['agent_name']].append(session)

                for agent_name, sessions in by_agent.items():
                    f.write(f"### {agent_name}\n\n")

                    for session in sessions:
                        title = self._extract_session_title(session)
                        ts = session.get('timestamp', '')
                        time_part = ''
                        if ts and self._parse_timestamp(ts) != datetime.min:
                            dt = self._parse_timestamp(ts)
                            time_part = dt.strftime('%H:%M:%S')

                        f.write(f"#### {time_part} — {title}\n\n")

                        conv_text = self.extract_conversation_text(session)
                        if conv_text:
                            f.write(conv_text)
                            f.write('\n')

                        f.write('---\n\n')

                f.write('\n')

            # Statistics
            f.write('## 统计\n\n')

            agent_count = defaultdict(int)
            for agent_name, sessions in results.items():
                agent_count[agent_name] = len(sessions)

            f.write('| Agent | 会话数 |\n')
            f.write('|-------|--------|\n')
            for agent_name, count in sorted(agent_count.items(), key=lambda x: x[1], reverse=True):
                f.write(f'| {agent_name} | {count} |\n')

        print(f"[OK] Markdown已保存到: {output_file}")

    def print_summary(self, results: Dict[str, List[Dict]]):
        """打印摘要"""
        print("\n" + "=" * 80)
        print("AI Coding Agent 会话历史")
        print("=" * 80)

        total = 0
        for agent_name, sessions in results.items():
            print(f"\n[{agent_name}]: {len(sessions)} 条会话")

            if sessions:
                for i, session in enumerate(sessions[:5], 1):
                    title = self._extract_session_title(session)
                    ts = session.get('timestamp', 'Unknown')
                    print(f"  {i}. [{ts[:19]}] {title[:60]}")

                if len(sessions) > 5:
                    print(f"  ... 还有 {len(sessions) - 5} 条记录")

            total += len(sessions)

        print("\n" + "=" * 80)
        print(f"总计: {total} 条会话记录")


def main():
    """主函数"""
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print("=== AI Coding Agent 会话历史读取工具 ===\n")

    reader = AgentHistoryReader()

    print("步骤1: 检测已安装的AI Agent...")
    detected = reader.detect_agents()

    if not detected:
        print("\n[FAIL] 未检测到任何AI Coding Agent")
        print("\n请确保已安装以下工具之一:")
        print("  - Claude Code (claude code)")
        print("  - Cursor (cursor)")
        print("  - GitHub Copilot (VS Code扩展)")
        print("  - Windsurf")
        print("  - Ollama (ollama)")
        return

    print("\n步骤2: 读取会话历史...")
    results = reader.read_all_agent_history()

    if not any(results.values()):
        print("\n[WARN] 未找到任何会话历史")
        print("可能原因:")
        print("  - 尚未使用这些Agent工具")
        print("  - 会话数据存储在其他位置")
        return

    reader.print_summary(results)

    print("\n步骤3: 正在导出...")
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')
    os.makedirs(output_dir, exist_ok=True)

    reader.export_to_json(results, os.path.join(output_dir, f'agent_history_{timestamp}.json'))
    reader.export_to_conversation_md(results, os.path.join(output_dir, f'agent_history_{timestamp}.md'))

    print("\n[DONE] 导出完成！")
    print(f"  - 文件保存在: {output_dir}")


if __name__ == '__main__':
    main()