"""Performance metrics logging for monitoring app latencies."""

import time
from dataclasses import dataclass
from pathlib import Path
from typing import ContextManager, Iterator
from contextlib import contextmanager


@dataclass
class LatencyRecord:
    """Record of a single operation's latency."""
    operation: str
    duration_ms: float
    timestamp: float
    metadata: dict | None = None
    
    def __str__(self) -> str:
        meta_str = ""
        if self.metadata:
            meta_str = f" | {self.metadata}"
        return f"[{self.operation:20}] {self.duration_ms:7.2f}ms{meta_str}"


class PerformanceLogger:
    """Simple performance metrics logger with file output."""
    
    def __init__(self, log_file: str | Path | None = None):
        """
        Initialize performance logger.
        
        Args:
            log_file: Path to log file, or None to disable file logging
        """
        self.log_file = Path(log_file) if log_file else None
        self._records: list[LatencyRecord] = []
        
        if self.log_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
    
    def log_operation(
        self,
        operation: str,
        duration_ms: float,
        metadata: dict | None = None,
    ) -> None:
        """Log a completed operation's latency."""
        record = LatencyRecord(
            operation=operation,
            duration_ms=duration_ms,
            timestamp=time.time(),
            metadata=metadata,
        )
        self._records.append(record)
        
        # Print to console
        print(f"  ⏱  {record}")
        
        # Write to file if enabled
        if self.log_file:
            try:
                with open(self.log_file, "a") as f:
                    f.write(f"{record}\n")
            except IOError:
                pass
    
    @contextmanager
    def timer(
        self,
        operation: str,
        metadata: dict | None = None,
    ) -> Iterator[None]:
        """Context manager to measure operation latency."""
        start_time = time.time()
        try:
            yield
        finally:
            duration_ms = (time.time() - start_time) * 1000
            self.log_operation(operation, duration_ms, metadata)
    
    def get_summary(self) -> str:
        """Get summary statistics of logged operations."""
        if not self._records:
            return "No operations logged yet."
        
        # Group by operation
        operations: dict[str, list[float]] = {}
        for record in self._records:
            if record.operation not in operations:
                operations[record.operation] = []
            operations[record.operation].append(record.duration_ms)
        
        # Generate summary
        lines = ["Performance Summary:", ""]
        for op_name, durations in sorted(operations.items()):
            count = len(durations)
            avg = sum(durations) / count
            min_d = min(durations)
            max_d = max(durations)
            lines.append(
                f"  {op_name:20} | count={count:3} | "
                f"avg={avg:7.2f}ms | min={min_d:7.2f}ms | max={max_d:7.2f}ms"
            )
        
        return "\n".join(lines)
    
    def clear(self) -> None:
        """Clear all logged records."""
        self._records.clear()


# Global performance logger
_perf_logger: PerformanceLogger | None = None


def get_perf_logger() -> PerformanceLogger:
    """Get or create the global performance logger."""
    global _perf_logger
    if _perf_logger is None:
        # Log to ~/.ollie_perf.log by default
        log_file = Path.home() / ".ollie_perf.log"
        _perf_logger = PerformanceLogger(log_file)
    return _perf_logger


def log_latency(
    operation: str,
    duration_ms: float,
    metadata: dict | None = None,
) -> None:
    """Log an operation's latency using the global logger."""
    get_perf_logger().log_operation(operation, duration_ms, metadata)


@contextmanager
def measure_latency(
    operation: str,
    metadata: dict | None = None,
) -> Iterator[None]:
    """Context manager to measure and log operation latency."""
    with get_perf_logger().timer(operation, metadata):
        yield
