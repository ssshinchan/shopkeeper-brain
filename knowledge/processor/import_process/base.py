"""
导入处理节点的基类

定义统一的节点接口规范，并提供通用功能
"""

import time
from abc import ABC, abstractmethod
from typing import TypeVar, Optional
import logging

from knowledge.processor.import_process.config import ImportConfig, get_config
from knowledge.processor.import_process.exceptions import ImportProcessError
from utils.task_util import add_running_task, add_done_task, add_node_duration

T = TypeVar("T")  # 通用的状态类型


class BaseNode(ABC):
    """
    导入处理节点的基类

    所有的节点类都需要继承这个基类，并实现process方法。
    基类提供了统一的日志输出、任务追踪和错误处理功能。

    使用示例:
        class MyNode(BaseNode):
            name = "my_node"

            def process(self, state):
                # 实现具体的处理逻辑
                return state

        # 作为LangGraph的节点使用
        node = MyNode()
        workflow.add_node("my_node", node)
    """

    name: str = "base_node"  # 节点名称，子类需要重写

    def __init__(self, config: Optional[ImportConfig] = None):
        """
        初始化节点

        Args:
            config: 配置对象，如果未提供则使用全局配置
        """
        self.config = config or get_config()
        self.logger = logging.getLogger(f"import.{self.name}")

    def __call__(self, state: T) -> T:
        """
        节点执行的入口点

        LangGraph调用节点时会调用这个方法。
        提供统一的日志输出、任务追踪和异常处理。

        Args:
            state: 图的状态字典

        Returns:
            更新后的状态字典

        Raises:
            ImportProcessError: 节点执行失败时抛出
        """

        self.logger.info(f"--- {self.name} 开始 ---")

        try:
            task_id = state.get("task_id")
            start_time = time.time()
            add_running_task(task_id, self.name)

            result = self.process(state)
            self.logger.info(f"--- {self.name} 完成 ---")

            add_done_task(task_id, self.name)
            add_node_duration(task_id, self.name, time.time() - start_time)

            return result
        except ImportProcessError:
            # 已经是自定义异常，直接抛出
            raise
        except Exception as e:
            self.logger.error(f"{self.name} 执行失败: {e}")
            raise ImportProcessError(
                message=str(e),
                node_name=self.name,
                cause=e
            )

    @abstractmethod
    def process(self, state: T) -> T:
        """
        节点的核心处理逻辑

        子类必须实现这个方法。

        Args:
            state: 图的状态字典

        Returns:
            更新后的状态字典
        """
        pass

    def log_step(self, step_name: str, message: str = ""):
        """
        记录步骤日志

        Args:
            step_name: 步骤名称
            message: 补充信息
        """
        log_msg = f"[{step_name}]"
        if message:
            log_msg += f" {message}"
        self.logger.info(log_msg)


# 设置日志格式
def setup_logging(level: int = logging.INFO):
    """
    设置导入处理的日志配置

    Args:
        level: 日志级别
    """
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )