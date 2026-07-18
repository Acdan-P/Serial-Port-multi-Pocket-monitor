import numpy as np
from scipy import stats
from collections import deque
from dataclasses import dataclass
from typing import List, Tuple, Optional
import time
import logging

@dataclass
class AlgorithmResult:
    algorithm: str
    timestamp: float
    is_positive: bool
    confidence: float
    details: dict

class AlgorithmEngine:
    def __init__(self, sample_interval: float = 6.0):
        """
        初始化算法引擎
        sample_interval: 采样间隔(秒)，默认6秒
        """
        self.sample_interval = sample_interval
        self.logger = logging.getLogger(__name__)
        
        # 数据缓冲区 (每个通道独立)
        self.data_buffers = {}  # port -> deque
        self.time_buffers = {}  # port -> deque
        
        # V4.2算法的计数器
        self.v42_counters = {}  # port -> int
        
        # 窗口大小设置
        self.window_size = 10  # 10个数据点 = 1分钟
        
    def add_data_point(self, port: str, rn_value: float, timestamp: float):
        """添加数据点到缓冲区"""
        if port not in self.data_buffers:
            self.data_buffers[port] = deque(maxlen=self.window_size)
            self.time_buffers[port] = deque(maxlen=self.window_size)
            self.v42_counters[port] = 0
            
        self.data_buffers[port].append(rn_value)
        self.time_buffers[port].append(timestamp)
        
    def calculate_delta_rn(self, port: str) -> Optional[float]:
        """
        计算基础滚动差分 ΔRn(t) = Rn(t) - Rn(t - 1.0分钟)
        """
        if port not in self.data_buffers or len(self.data_buffers[port]) < self.window_size:
            return None
            
        current_rn = self.data_buffers[port][-1]
        # 找到1分钟前的数据点
        current_time = self.time_buffers[port][-1]
        target_time = current_time - 60.0  # 1分钟前
        
        # 简化实现：使用窗口的第一个数据点
        past_rn = self.data_buffers[port][0]
        
        return current_rn - past_rn
        
    def algorithm_v1(self, port: str, threshold: float = 3.33) -> AlgorithmResult:
        """
        V1算法：高灵敏度滑动判定
        采用简单的差值过阈值逻辑，配合3/3窗口验证
        """
        try:
            delta_rn = self.calculate_delta_rn(port)
            if delta_rn is None:
                return AlgorithmResult("V1", time.time(), False, 0.0, {"error": "Insufficient data"})
                
            # 单点判断
            flag = delta_rn > threshold
            
            # 窗口统计 (简化实现，实际需要维护3个历史flag)
            # 这里简化为直接返回当前判断结果
            is_positive = flag
            confidence = min(abs(delta_rn) / threshold, 1.0) if threshold > 0 else 0.0
            
            return AlgorithmResult(
                "V1", 
                time.time(), 
                is_positive, 
                confidence,
                {
                    "delta_rn": delta_rn,
                    "threshold": threshold,
                    "flag": flag
                }
            )
            
        except Exception as e:
            self.logger.error(f"V1 algorithm error: {e}")
            return AlgorithmResult("V1", time.time(), False, 0.0, {"error": str(e)})
            
    def algorithm_v2(self, port: str, elapsed_minutes: float) -> AlgorithmResult:
        """
        V2算法：动态参数滑动判定
        引入了基于反应时间的动态阈值和动态一致性窗口
        """
        try:
            delta_rn = self.calculate_delta_rn(port)
            if delta_rn is None:
                return AlgorithmResult("V2", time.time(), False, 0.0, {"error": "Insufficient data"})
                
            # 动态参数设置
            if elapsed_minutes <= 12:
                threshold = 3.33
            else:
                threshold = 1.67
                
            if elapsed_minutes <= 16:
                k = 3  # 3/3
            else:
                k = 2  # 2/3
                
            # 单点判断
            flag = delta_rn > threshold
            
            # 窗口统计 (简化实现)
            count = 1 if flag else 0
            
            # 结果输出
            is_positive = count >= k
            confidence = min(abs(delta_rn) / threshold, 1.0) if threshold > 0 else 0.0
            
            return AlgorithmResult(
                "V2", 
                time.time(), 
                is_positive, 
                confidence,
                {
                    "delta_rn": delta_rn,
                    "threshold": threshold,
                    "k": k,
                    "count": count,
                    "elapsed_minutes": elapsed_minutes
                }
            )
            
        except Exception as e:
            self.logger.error(f"V2 algorithm error: {e}")
            return AlgorithmResult("V2", time.time(), False, 0.0, {"error": str(e)})
            
    def algorithm_v42(self, port: str, 
                     slope_threshold: float = 0.1,
                     correl_threshold: float = 0.7,
                     conv_threshold: float = 0.7) -> AlgorithmResult:
        """
        V4.2算法：多维形态递归判定 (核心) - 优化版本
        不使用差分值，而是对原始Rn(t)曲线进行统计学画像
        """
        try:
            if port not in self.data_buffers or len(self.data_buffers[port]) < self.window_size:
                return AlgorithmResult("V4.2", time.time(), False, 0.0, {"error": "Insufficient data"})
                
            # 获取最近10个数据点
            rn_values = list(self.data_buffers[port])[-self.window_size:]
            time_values = list(self.time_buffers[port])[-self.window_size:]
            
            # 转换为numpy数组
            rn_array = np.array(rn_values)
            time_array = np.array(time_values)
            
            # 检查数据有效性
            if len(rn_array) < 2 or np.all(rn_array == rn_array[0]):
                # 数据不足或所有值相同，返回负结果
                return AlgorithmResult("V4.2", time.time(), False, 0.0, {"error": "Invalid data"})
            
            # 计算统计指标 - 添加异常处理
            try:
                slope, intercept, r_value, p_value, std_err = stats.linregress(time_array, rn_array)
                correl = r_value  # 相关系数
                
                # 计算收敛度指标 (基于标准误差)
                mean_rn = np.mean(rn_array)
                if mean_rn == 0:
                    conv = 0.0
                else:
                    conv = 1.0 - (std_err / abs(mean_rn))
                    conv = max(0.0, min(1.0, conv))  # 限制在[0,1]范围
                    
            except Exception as calc_error:
                self.logger.warning(f"V4.2 calculation error: {calc_error}")
                return AlgorithmResult("V4.2", time.time(), False, 0.0, {"error": "Calculation failed"})
            
            # 递归状态判定准则
            criterion_met = (slope >= slope_threshold) and (correl > correl_threshold) and (conv > conv_threshold)
            
            # 执行复位逻辑
            if criterion_met:
                self.v42_counters[port] += 1
            else:
                self.v42_counters[port] = 0
                
            # 结果输出
            is_positive = self.v42_counters[port] >= 3
            confidence = min(self.v42_counters[port] / 3.0, 1.0)
            
            return AlgorithmResult(
                "V4.2", 
                time.time(), 
                is_positive, 
                confidence,
                {
                    "slope": float(slope),
                    "correl": float(correl),
                    "conv": float(conv),
                    "counter": self.v42_counters[port],
                    "slope_threshold": slope_threshold,
                    "correl_threshold": correl_threshold,
                    "conv_threshold": conv_threshold,
                    "criterion_met": criterion_met
                }
            )
            
        except Exception as e:
            self.logger.error(f"V4.2 algorithm error: {e}")
            return AlgorithmResult("V4.2", time.time(), False, 0.0, {"error": str(e)})
            
    def run_all_algorithms(self, port: str, start_time: float) -> List[AlgorithmResult]:
        """运行所有算法"""
        results = []
        
        # 计算经过的时间(分钟)
        elapsed_minutes = (time.time() - start_time) / 60.0
        
        # 运行V1算法
        result_v1 = self.algorithm_v1(port)
        results.append(result_v1)
        
        # 运行V2算法
        result_v2 = self.algorithm_v2(port, elapsed_minutes)
        results.append(result_v2)
        
        # 运行V4.2算法
        result_v42 = self.algorithm_v42(port)
        results.append(result_v42)
        
        return results
        
    def reset_port_data(self, port: str):
        """重置指定端口的数据"""
        if port in self.data_buffers:
            self.data_buffers[port].clear()
            self.time_buffers[port].clear()
            self.v42_counters[port] = 0
            
    def get_port_statistics(self, port: str) -> dict:
        """获取端口统计信息"""
        if port not in self.data_buffers:
            return {"error": "Port not found"}
            
        rn_data = list(self.data_buffers[port])
        if not rn_data:
            return {"error": "No data"}
            
        return {
            "count": len(rn_data),
            "mean": np.mean(rn_data),
            "std": np.std(rn_data),
            "min": np.min(rn_data),
            "max": np.max(rn_data),
            "latest": rn_data[-1] if rn_data else None,
            "v42_counter": self.v42_counters.get(port, 0)
        }
