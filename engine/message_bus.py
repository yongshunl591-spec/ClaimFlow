"""进程内消息总线 - 基于 asyncio.Queue"""
import asyncio
from datetime import datetime
from typing import Optional
from collections import defaultdict
from models.schemas import MessagePayload


class MessageBus:
    """异步消息总线，支持点对点和广播消息"""

    def __init__(self):
        # 每个 agent 一个队列
        self._queues: dict[str, asyncio.Queue] = defaultdict(asyncio.Queue)
        # 广播队列
        self._broadcast_queue: asyncio.Queue = asyncio.Queue()
        # 消息日志
        self._log: list[dict] = []
        self._lock = asyncio.Lock()

    def register(self, agent_name: str):
        """注册 Agent 到消息总线"""
        if agent_name not in self._queues:
            self._queues[agent_name] = asyncio.Queue()
            print(f"[消息总线] Agent '{agent_name}' 已注册")

    async def send(self, message: MessagePayload):
        """发送点对点消息"""
        async with self._lock:
            self._log.append(message.model_dump())
            target = message.to_agent
            if target and target in self._queues:
                await self._queues[target].put(message)
                print(f"[消息总线] {message.from_agent} → {target}: {message.msg_type}")
            elif target is None:
                # 广播
                for name, queue in self._queues.items():
                    if name != message.from_agent:
                        await queue.put(message)
                print(f"[消息总线] {message.from_agent} → 广播: {message.msg_type}")

    async def receive(self, agent_name: str, timeout: float = 0.1) -> Optional[MessagePayload]:
        """接收消息（非阻塞，超时返回None）"""
        if agent_name not in self._queues:
            return None
        try:
            msg = await asyncio.wait_for(self._queues[agent_name].get(), timeout=timeout)
            return msg
        except asyncio.TimeoutError:
            return None

    async def broadcast(self, from_agent: str, msg_type: str, payload: dict):
        """广播消息给所有 Agent"""
        msg = MessagePayload(
            from_agent=from_agent,
            to_agent=None,
            msg_type=msg_type,
            payload=payload,
            timestamp=datetime.now().isoformat()
        )
        async with self._lock:
            self._log.append(msg.model_dump())
            for name, queue in self._queues.items():
                if name != from_agent:
                    await queue.put(msg)
        print(f"[消息总线] {from_agent} 广播: {msg_type}")

    def get_log(self, limit: int = 50) -> list[dict]:
        """获取消息日志"""
        return self._log[-limit:]

    def get_queue_size(self, agent_name: str) -> int:
        """获取 Agent 队列中的消息数量"""
        if agent_name in self._queues:
            return self._queues[agent_name].qsize()
        return 0
