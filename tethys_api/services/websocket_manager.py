"""
WebSocket manager for real-time communication.
Handles broadcasting progress, GPU stats, and logs to connected clients.
"""
import asyncio
import json
from typing import Dict, Set, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
from fastapi import WebSocket
import logging

logger = logging.getLogger(__name__)


@dataclass
class WebSocketConnection:
    """Represents an active WebSocket connection."""
    websocket: WebSocket
    connected_at: datetime = field(default_factory=datetime.now)
    subscriptions: Set[str] = field(default_factory=set)


class WebSocketManager:
    """
    Manages WebSocket connections and message broadcasting.
    
    Supports multiple channels:
    - progress: Job progress updates
    - gpu: GPU utilization stats
    - logs: System and analysis logs
    - status: General system status
    """
    
    def __init__(self):
        self._connections: Dict[str, WebSocketConnection] = {}
        self._lock = asyncio.Lock()
    
    async def connect(self, websocket: WebSocket, client_id: str) -> None:
        """Accept and register a new WebSocket connection."""
        await websocket.accept()
        async with self._lock:
            self._connections[client_id] = WebSocketConnection(
                websocket=websocket,
                subscriptions={"progress", "gpu", "logs", "status"}
            )
        logger.info(f"WebSocket client connected: {client_id}")
    
    async def disconnect(self, client_id: str) -> None:
        """Remove a WebSocket connection."""
        async with self._lock:
            if client_id in self._connections:
                del self._connections[client_id]
        logger.info(f"WebSocket client disconnected: {client_id}")
    
    async def subscribe(self, client_id: str, channels: Set[str]) -> None:
        """Subscribe a client to specific channels."""
        async with self._lock:
            if client_id in self._connections:
                self._connections[client_id].subscriptions.update(channels)
    
    async def unsubscribe(self, client_id: str, channels: Set[str]) -> None:
        """Unsubscribe a client from specific channels."""
        async with self._lock:
            if client_id in self._connections:
                self._connections[client_id].subscriptions -= channels
    
    async def _send_to_client(self, client_id: str, message: dict) -> bool:
        """Send a message to a specific client. Returns False if failed."""
        conn = self._connections.get(client_id)
        if not conn:
            return False
        try:
            await conn.websocket.send_json(message)
            return True
        except Exception as e:
            logger.warning(f"Failed to send to client {client_id}: {e}")
            return False
    
    async def broadcast(self, channel: str, data: Any) -> int:
        """
        Broadcast a message to all clients subscribed to a channel.
        Returns the number of clients that received the message.
        """
        message = {
            "channel": channel,
            "timestamp": datetime.now().isoformat(),
            "data": data
        }
        
        sent_count = 0
        failed_clients = []
        
        async with self._lock:
            clients = list(self._connections.items())
        
        for client_id, conn in clients:
            if channel in conn.subscriptions:
                success = await self._send_to_client(client_id, message)
                if success:
                    sent_count += 1
                else:
                    failed_clients.append(client_id)
        
        # Clean up failed connections
        for client_id in failed_clients:
            await self.disconnect(client_id)
        
        return sent_count
    
    async def broadcast_progress(
        self,
        job_id: str,
        current_file: int,
        total_files: int,
        current_batch: int,
        total_batches: int,
        current_filename: Optional[str] = None,
        status: str = "running"
    ) -> int:
        """Broadcast job progress update."""
        percentage = (current_file / total_files * 100) if total_files > 0 else 0
        return await self.broadcast("progress", {
            "job_id": job_id,
            "status": status,
            "current_file": current_file,
            "total_files": total_files,
            "current_batch": current_batch,
            "total_batches": total_batches,
            "percentage": round(percentage, 1),
            "current_filename": current_filename
        })
    
    async def broadcast_gpu_stats(
        self,
        gpu_index: int = 0,
        utilization: float = 0.0,
        memory_used: float = 0.0,
        memory_total: float = 0.0,
        temperature: Optional[float] = None
    ) -> int:
        """Broadcast GPU utilization stats."""
        return await self.broadcast("gpu", {
            "gpu_index": gpu_index,
            "utilization": round(utilization, 1),
            "memory_used_gb": round(memory_used, 2),
            "memory_total_gb": round(memory_total, 2),
            "memory_percent": round(memory_used / memory_total * 100, 1) if memory_total > 0 else 0,
            "temperature_c": temperature
        })
    
    async def broadcast_log(
        self,
        level: str,
        message: str,
        source: Optional[str] = None
    ) -> int:
        """Broadcast a log message."""
        return await self.broadcast("logs", {
            "level": level,
            "message": message,
            "source": source or "system"
        })
    
    async def broadcast_status(self, status: str, details: Optional[dict] = None) -> int:
        """Broadcast system status update."""
        return await self.broadcast("status", {
            "status": status,
            "details": details or {}
        })
    
    @property
    def connection_count(self) -> int:
        """Return the number of active connections."""
        return len(self._connections)


# Global WebSocket manager instance
ws_manager = WebSocketManager()
