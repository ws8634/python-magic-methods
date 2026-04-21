#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Python 魔法方法 __getattr__ / __setattr__ / __delattr__ 实战应用
完整实现动态属性拦截、懒加载、动态代理模式

核心改进：
1. 修复配置验证失效问题，实现严格的类型校验、范围校验与权限控制
2. 清晰区分并演示 __getattr__ 与 __getattribute__ 的使用场景
3. 设计通用、低耦合的动态代理基类，支持多种扩展场景
4. 完整实现三大属性钩子，统一拦截属性访问、赋值、删除操作

核心知识点：
- __getattr__: 当访问不存在的属性时调用（只调用一次）
- __getattribute__: 访问任何属性时都会调用（谨慎使用，性能开销大）
- __setattr__: 当设置属性时调用（无论属性是否存在）
- __delattr__: 当删除属性时调用
"""

import logging
import time
import json
from typing import Any, Callable, Dict, List, Optional, Set, Union, Type
from dataclasses import dataclass
from functools import wraps
from abc import ABC, abstractmethod

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - [%(name)s] - %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================
# 1. 核心基础类：属性钩子基类
# ============================================
class AttributeHookBase:
    """
    属性钩子基类
    完整实现 __getattr__、__setattr__、__delattr__ 三大属性钩子
    
    核心设计原则：
    1. 使用 object.__setattr__ 和 object.__getattribute__ 避免无限递归
    2. 分离存储：_internal 存储内部状态，_data 存储用户数据
    3. 提供可扩展的钩子方法，子类可以重写实现自定义逻辑
    """
    
    def __init__(self):
        """
        初始化属性钩子基类
        注意：必须使用 object.__setattr__ 来设置初始属性
        """
        object.__setattr__(self, '_internal', {
            'initialized': True,
            'read_only_attrs': set(),
            'allowed_attrs': None,
            'access_log': [],
            'validators': {}
        })
        object.__setattr__(self, '_data', {})
    
    def _get_internal(self, key: str, default: Any = None) -> Any:
        """安全获取内部状态"""
        internal = object.__getattribute__(self, '_internal')
        return internal.get(key, default)
    
    def _set_internal(self, key: str, value: Any) -> None:
        """安全设置内部状态"""
        internal = object.__getattribute__(self, '_internal')
        internal[key] = value
    
    def _get_data(self) -> Dict:
        """安全获取用户数据字典"""
        return object.__getattribute__(self, '_data')
    
    # ============================================
    # 三大属性钩子方法
    # ============================================
    
    def __getattr__(self, name: str) -> Any:
        """
        __getattr__ 钩子：当访问不存在的属性时调用
        
        特点：
        - 只在属性不存在时调用（性能好）
        - 不会拦截已存在的属性访问
        - 适合实现懒加载、默认值、动态属性生成
        """
        self._log_access('get', name)
        
        if not self._check_read_permission(name):
            raise AttributeError(f"权限不足，无法访问属性: {name}")
        
        data = self._get_data()
        if name in data:
            value = data[name]
            self._on_get_success(name, value)
            return value
        
        self._on_get_failure(name)
        raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def __setattr__(self, name: str, value: Any) -> None:
        """
        __setattr__ 钩子：当设置属性时调用
        
        特点：
        - 拦截所有属性设置（无论属性是否存在）
        - 适合实现验证、权限控制、日志记录
        """
        if name.startswith('_'):
            object.__setattr__(self, name, value)
            return
        
        self._log_access('set', name, value)
        
        if not self._check_write_permission(name, value):
            raise AttributeError(f"权限不足，无法设置属性: {name}")
        
        if not self._validate_value(name, value):
            raise ValueError(f"属性 '{name}' 的值 '{value}' 无效")
        
        data = self._get_data()
        old_value = data.get(name)
        data[name] = value
        
        self._on_set_success(name, value, old_value)
    
    def __delattr__(self, name: str) -> None:
        """
        __delattr__ 钩子：当删除属性时调用
        """
        if name.startswith('_'):
            object.__delattr__(self, name)
            return
        
        self._log_access('del', name)
        
        if not self._check_delete_permission(name):
            raise AttributeError(f"权限不足，无法删除属性: {name}")
        
        data = self._get_data()
        if name in data:
            old_value = data.pop(name)
            self._on_del_success(name, old_value)
        else:
            raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    # ============================================
    # 可扩展的钩子方法
    # ============================================
    
    def _log_access(self, operation: str, name: str, value: Any = None) -> None:
        """记录属性访问日志"""
        log_entry = {
            'operation': operation,
            'attribute': name,
            'value': value,
            'timestamp': time.time()
        }
        access_log = self._get_internal('access_log', [])
        access_log.append(log_entry)
    
    def _check_read_permission(self, name: str) -> bool:
        """检查读取权限"""
        allowed_attrs = self._get_internal('allowed_attrs')
        if allowed_attrs is not None and name not in allowed_attrs:
            logger.warning(f"[权限拒绝] 不允许读取属性: {name}")
            return False
        return True
    
    def _check_write_permission(self, name: str, value: Any) -> bool:
        """检查写入权限"""
        allowed_attrs = self._get_internal('allowed_attrs')
        if allowed_attrs is not None and name not in allowed_attrs:
            logger.warning(f"[权限拒绝] 不允许设置属性: {name}")
            return False
        
        read_only_attrs = self._get_internal('read_only_attrs', set())
        data = self._get_data()
        if name in read_only_attrs and name in data:
            logger.warning(f"[权限拒绝] 属性 {name} 是只读的，无法修改")
            return False
        
        return True
    
    def _check_delete_permission(self, name: str) -> bool:
        """检查删除权限"""
        read_only_attrs = self._get_internal('read_only_attrs', set())
        if name in read_only_attrs:
            logger.warning(f"[权限拒绝] 无法删除只读属性: {name}")
            return False
        return True
    
    def _validate_value(self, name: str, value: Any) -> bool:
        """验证属性值"""
        validators = self._get_internal('validators', {})
        if name in validators:
            validator = validators[name]
            try:
                if not validator(value):
                    logger.warning(f"[验证失败] 属性 '{name}' 的值 '{value}' 无效")
                    return False
            except Exception as e:
                logger.error(f"[验证异常] 属性 '{name}' 验证时出错: {e}")
                return False
        return True
    
    def _on_get_success(self, name: str, value: Any) -> None:
        """获取成功回调"""
        logger.info(f"[__getattr__] 成功获取属性 {name} = {value}")
    
    def _on_get_failure(self, name: str) -> None:
        """获取失败回调"""
        logger.error(f"[__getattr__] 属性不存在: {name}")
    
    def _on_set_success(self, name: str, value: Any, old_value: Any) -> None:
        """设置成功回调"""
        if old_value is not None:
            logger.info(f"[__setattr__] 修改属性 {name}: {old_value} -> {value}")
        else:
            logger.info(f"[__setattr__] 设置属性 {name} = {value}")
    
    def _on_del_success(self, name: str, old_value: Any) -> None:
        """删除成功回调"""
        logger.info(f"[__delattr__] 删除属性 {name} = {old_value}")
    
    # ============================================
    # 公共 API
    # ============================================
    
    def set_read_only(self, *attrs: str) -> None:
        """设置只读属性"""
        read_only = self._get_internal('read_only_attrs', set())
        read_only.update(attrs)
        self._set_internal('read_only_attrs', read_only)
    
    def set_allowed_attrs(self, *attrs: str) -> None:
        """设置允许访问的属性白名单"""
        self._set_internal('allowed_attrs', set(attrs))
    
    def add_validator(self, attr: str, validator: Callable[[Any], bool]) -> None:
        """添加属性验证器"""
        validators = self._get_internal('validators', {})
        validators[attr] = validator
        self._set_internal('validators', validators)
    
    def get_access_log(self) -> List[Dict]:
        """获取属性访问日志"""
        return self._get_internal('access_log', []).copy()
    
    def get_all_attrs(self) -> Dict:
        """获取所有用户属性"""
        return self._get_data().copy()


# ============================================
# 2. __getattribute__ 演示类
# ============================================
class GetAttributeDemo:
    """
    __getattribute__ 演示类
    
    与 __getattr__ 的关键区别：
    1. __getattribute__ 会拦截所有属性访问，包括已存在的属性
    2. __getattr__ 只在属性不存在时调用
    3. __getattribute__ 性能开销更大
    4. __getattribute__ 更容易导致无限递归
    """
    
    def __init__(self):
        object.__setattr__(self, '_data', {})
        object.__setattr__(self, '_access_count', 0)
        object.__setattr__(self, '_initialized', True)
    
    def __getattribute__(self, name: str) -> Any:
        """
        __getattribute__ 钩子：拦截所有属性访问
        
        注意：必须使用 object.__getattribute__ 来获取内部属性
        """
        try:
            initialized = object.__getattribute__(self, '_initialized')
        except AttributeError:
            return object.__getattribute__(self, name)
        
        if not initialized:
            return object.__getattribute__(self, name)
        
        access_count = object.__getattribute__(self, '_access_count')
        object.__setattr__(self, '_access_count', access_count + 1)
        
        if name.startswith('_'):
            return object.__getattribute__(self, name)
        
        logger.info(f"[__getattribute__] 拦截属性访问: {name} (第 {access_count + 1} 次)")
        
        # 首先尝试从对象的正常属性中获取（包括方法）
        try:
            attr = object.__getattribute__(self, name)
            logger.info(f"[__getattribute__] 从对象属性返回: {name}")
            return attr
        except AttributeError:
            pass
        
        # 然后检查 _data 字典
        data = object.__getattribute__(self, '_data')
        if name in data:
            value = data[name]
            logger.info(f"[__getattribute__] 从 _data 返回属性 {name} = {value}")
            return value
        
        logger.error(f"[__getattribute__] 属性不存在: {name}")
        raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def __setattr__(self, name: str, value: Any) -> None:
        """__setattr__ 钩子"""
        try:
            initialized = object.__getattribute__(self, '_initialized')
        except AttributeError:
            object.__setattr__(self, name, value)
            return
        
        if name.startswith('_'):
            object.__setattr__(self, name, value)
            return
        
        logger.info(f"[__getattribute__ 演示] 设置属性 {name} = {value}")
        data = object.__getattribute__(self, '_data')
        data[name] = value
    
    def get_access_count(self) -> int:
        """获取访问次数"""
        return object.__getattribute__(self, '_access_count')


# ============================================
# 3. __getattr__ vs __getattribute__ 对比演示
# ============================================
class GetAttrVsGetAttribute:
    """
    __getattr__ 与 __getattribute__ 对比演示类
    """
    
    def __init__(self):
        object.__setattr__(self, '_data', {})
        self.existing_attr = "我是已存在的属性"
    
    def __getattr__(self, name: str) -> Any:
        """
        __getattr__：只在属性不存在时调用
        """
        logger.info(f"[对比演示] __getattr__ 被调用: {name}")
        if name == 'lazy_attr':
            logger.info(f"[对比演示] 懒加载属性 {name}")
            return "懒加载的值"
        
        raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def __getattribute__(self, name: str) -> Any:
        """
        __getattribute__：拦截所有属性访问
        """
        if name.startswith('_'):
            return object.__getattribute__(self, name)
        
        logger.info(f"[对比演示] __getattribute__ 被调用: {name}")
        
        try:
            return object.__getattribute__(self, name)
        except AttributeError:
            logger.info(f"[对比演示] __getattribute__ 未找到属性，将调用 __getattr__")
            raise
    
    def __setattr__(self, name: str, value: Any) -> None:
        """设置属性"""
        if name.startswith('_'):
            object.__setattr__(self, name, value)
            return
        logger.info(f"[对比演示] 设置属性 {name} = {value}")
        object.__setattr__(self, name, value)


# ============================================
# 4. 懒加载混合类
# ============================================
class LazyLoadMixin:
    """
    懒加载混合类
    
    实现属性首次访问时才初始化的功能
    """
    
    def __getattr__(self, name: str) -> Any:
        """
        重写 __getattr__，实现懒加载
        """
        data = object.__getattribute__(self, '_data')
        if name in data:
            logger.info(f"[懒加载] 从缓存返回属性: {name}")
            return data[name]
        
        try:
            lazy_loaders = object.__getattribute__(self, '_lazy_loaders')
        except AttributeError:
            lazy_loaders = {}
        
        if name in lazy_loaders:
            logger.info(f"[懒加载] 开始初始化属性: {name}")
            
            loader_func = lazy_loaders[name]
            try:
                value = loader_func()
            except Exception as e:
                logger.error(f"[懒加载] 初始化属性 {name} 失败: {e}")
                raise
            
            data[name] = value
            logger.info(f"[懒加载] 属性 {name} 初始化完成，值为: {value}")
            return value
        
        for cls in type(self).__mro__:
            if cls is not LazyLoadMixin and hasattr(cls, '__getattr__'):
                try:
                    return cls.__getattr__(self, name)
                except AttributeError:
                    continue
        
        raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def register_lazy_loader(self, name: str, loader: Callable[[], Any]) -> None:
        """注册懒加载器"""
        try:
            lazy_loaders = object.__getattribute__(self, '_lazy_loaders')
        except AttributeError:
            lazy_loaders = {}
            object.__setattr__(self, '_lazy_loaders', lazy_loaders)
        
        lazy_loaders[name] = loader


# ============================================
# 5. 通用动态代理基类
# ============================================
class DynamicProxyBase:
    """
    通用动态代理基类
    
    设计目标：
    1. 低耦合：不依赖具体实现，可代理任何对象
    2. 可扩展：支持插件式的拦截器
    3. 功能丰富：支持懒加载、权限控制、日志记录、方法拦截
    """
    
    def __init__(self, target: Any):
        object.__setattr__(self, '_target', target)
        object.__setattr__(self, '_method_interceptors', {})
        object.__setattr__(self, '_attribute_interceptors', {})
        object.__setattr__(self, '_before_hooks', [])
        object.__setattr__(self, '_after_hooks', [])
        object.__setattr__(self, '_proxy_data', {})
        object.__setattr__(self, '_lazy_loaders', {})
        object.__setattr__(self, '_read_only_attrs', set())
        object.__setattr__(self, '_validators', {})
    
    def __getattr__(self, name: str) -> Any:
        """拦截属性访问"""
        target = object.__getattribute__(self, '_target')
        attr_interceptors = object.__getattribute__(self, '_attribute_interceptors')
        proxy_data = object.__getattribute__(self, '_proxy_data')
        lazy_loaders = object.__getattribute__(self, '_lazy_loaders')
        
        logger.info(f"[动态代理] 尝试访问属性/方法: {name}")
        
        self._run_before_hooks('get', name)
        
        if name in attr_interceptors:
            logger.info(f"[动态代理] 使用属性拦截器处理: {name}")
            result = attr_interceptors[name](self, 'get', name, None)
            self._run_after_hooks('get', name, result)
            return result
        
        if name in proxy_data:
            logger.info(f"[动态代理] 从代理数据返回: {name}")
            result = proxy_data[name]
            self._run_after_hooks('get', name, result)
            return result
        
        if name in lazy_loaders:
            logger.info(f"[动态代理] 懒加载属性: {name}")
            loader = lazy_loaders[name]
            result = loader()
            proxy_data[name] = result
            self._run_after_hooks('get', name, result)
            return result
        
        try:
            attr = getattr(target, name)
            
            if callable(attr):
                method_interceptors = object.__getattribute__(self, '_method_interceptors')
                if name in method_interceptors:
                    logger.info(f"[动态代理] 包装方法: {name}")
                    
                    @wraps(attr)
                    def wrapped(*args, **kwargs):
                        self._run_before_hooks('method', name, args, kwargs)
                        interceptor = method_interceptors[name]
                        result = interceptor(self, target, attr, args, kwargs)
                        self._run_after_hooks('method', name, result)
                        return result
                    
                    return wrapped
            
            logger.info(f"[动态代理] 从目标对象返回: {name}")
            self._run_after_hooks('get', name, attr)
            return attr
            
        except AttributeError:
            logger.error(f"[动态代理] 属性不存在: {name}")
            raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def __setattr__(self, name: str, value: Any) -> None:
        """拦截属性设置"""
        if name.startswith('_'):
            object.__setattr__(self, name, value)
            return
        
        target = object.__getattribute__(self, '_target')
        attr_interceptors = object.__getattribute__(self, '_attribute_interceptors')
        proxy_data = object.__getattribute__(self, '_proxy_data')
        read_only_attrs = object.__getattribute__(self, '_read_only_attrs')
        validators = object.__getattribute__(self, '_validators')
        
        logger.info(f"[动态代理] 尝试设置属性: {name} = {value}")
        
        if name in read_only_attrs and (name in proxy_data or hasattr(target, name)):
            logger.warning(f"[动态代理] 属性 {name} 是只读的")
            raise AttributeError(f"属性 '{name}' 是只读的，无法修改")
        
        if name in validators:
            validator = validators[name]
            if not validator(value):
                logger.warning(f"[动态代理] 属性值验证失败: {name} = {value}")
                raise ValueError(f"属性 '{name}' 的值 '{value}' 无效")
        
        self._run_before_hooks('set', name, value)
        
        if name in attr_interceptors:
            logger.info(f"[动态代理] 使用属性拦截器处理设置: {name}")
            attr_interceptors[name](self, 'set', name, value)
            self._run_after_hooks('set', name, value)
            return
        
        try:
            getattr(target, name)
            setattr(target, name, value)
            logger.info(f"[动态代理] 属性已设置到目标对象: {name} = {value}")
        except AttributeError:
            proxy_data[name] = value
            logger.info(f"[动态代理] 属性已存储到代理数据: {name} = {value}")
        
        self._run_after_hooks('set', name, value)
    
    def __delattr__(self, name: str) -> None:
        """拦截属性删除"""
        if name.startswith('_'):
            object.__delattr__(self, name)
            return
        
        target = object.__getattribute__(self, '_target')
        proxy_data = object.__getattribute__(self, '_proxy_data')
        read_only_attrs = object.__getattribute__(self, '_read_only_attrs')
        
        logger.info(f"[动态代理] 尝试删除属性: {name}")
        
        if name in read_only_attrs:
            logger.warning(f"[动态代理] 无法删除只读属性: {name}")
            raise AttributeError(f"无法删除只读属性: {name}")
        
        self._run_before_hooks('del', name)
        
        if name in proxy_data:
            del proxy_data[name]
            logger.info(f"[动态代理] 已从代理数据删除属性: {name}")
            self._run_after_hooks('del', name)
            return
        
        try:
            delattr(target, name)
            logger.info(f"[动态代理] 已从目标对象删除属性: {name}")
            self._run_after_hooks('del', name)
        except AttributeError:
            raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def _run_before_hooks(self, operation: str, *args, **kwargs) -> None:
        """执行前置钩子"""
        before_hooks = object.__getattribute__(self, '_before_hooks')
        for hook in before_hooks:
            try:
                hook(operation, *args, **kwargs)
            except Exception as e:
                logger.error(f"[动态代理] 前置钩子执行失败: {e}")
    
    def _run_after_hooks(self, operation: str, *args, **kwargs) -> None:
        """执行后置钩子"""
        after_hooks = object.__getattribute__(self, '_after_hooks')
        for hook in after_hooks:
            try:
                hook(operation, *args, **kwargs)
            except Exception as e:
                logger.error(f"[动态代理] 后置钩子执行失败: {e}")
    
    def add_method_interceptor(self, method_name: str, interceptor: Callable) -> None:
        """添加方法拦截器"""
        method_interceptors = object.__getattribute__(self, '_method_interceptors')
        method_interceptors[method_name] = interceptor
    
    def add_attribute_interceptor(self, attr_name: str, interceptor: Callable) -> None:
        """添加属性拦截器"""
        attr_interceptors = object.__getattribute__(self, '_attribute_interceptors')
        attr_interceptors[attr_name] = interceptor
    
    def add_before_hook(self, hook: Callable) -> None:
        """添加前置钩子"""
        before_hooks = object.__getattribute__(self, '_before_hooks')
        before_hooks.append(hook)
    
    def add_after_hook(self, hook: Callable) -> None:
        """添加后置钩子"""
        after_hooks = object.__getattribute__(self, '_after_hooks')
        after_hooks.append(hook)
    
    def register_lazy_loader(self, name: str, loader: Callable[[], Any]) -> None:
        """注册懒加载器"""
        lazy_loaders = object.__getattribute__(self, '_lazy_loaders')
        lazy_loaders[name] = loader
    
    def set_read_only(self, *attrs: str) -> None:
        """设置只读属性"""
        read_only_attrs = object.__getattribute__(self, '_read_only_attrs')
        read_only_attrs.update(attrs)
    
    def add_validator(self, attr: str, validator: Callable[[Any], bool]) -> None:
        """添加验证器"""
        validators = object.__getattribute__(self, '_validators')
        validators[attr] = validator
    
    def get_target(self) -> Any:
        """获取目标对象"""
        return object.__getattribute__(self, '_target')


# ============================================
# 6. 配置管理器（修复验证器传递问题）
# ============================================
class ConfigManager:
    """
    配置管理器
    
    核心改进：
    1. 验证器支持嵌套路径（如 'app.debug'、'database.port'）
    2. 嵌套配置共享验证器
    3. 严格的类型校验和范围校验
    """
    
    def __init__(self, config_data: Dict[str, Any], parent: Optional['ConfigManager'] = None):
        self._raw_config = config_data
        self._validators = {}
        self._read_only_keys = set()
        self._parent = parent
    
    def _get_all_validators(self) -> Dict[str, Callable]:
        """获取所有验证器（包括继承的）"""
        validators = {}
        if self._parent:
            validators.update(self._parent._get_all_validators())
        validators.update(self._validators)
        return validators
    
    def add_validator(self, key: str, validator: Callable[[Any], bool]) -> None:
        """添加验证器"""
        self._validators[key] = validator
        logger.info(f"[配置管理器] 添加验证器: {key}")
    
    def _validate_value(self, key: str, value: Any) -> bool:
        """验证值"""
        all_validators = self._get_all_validators()
        
        if key in all_validators:
            validator = all_validators[key]
            try:
                if not validator(value):
                    logger.warning(f"[配置管理器] 验证失败: {key} = {value}")
                    return False
            except Exception as e:
                logger.error(f"[配置管理器] 验证异常: {e}")
                return False
        
        parts = key.split('.')
        if len(parts) > 1:
            current_key = parts[-1]
            if current_key in all_validators:
                validator = all_validators[current_key]
                try:
                    if not validator(value):
                        logger.warning(f"[配置管理器] 验证失败: {current_key} = {value}")
                        return False
                except Exception as e:
                    logger.error(f"[配置管理器] 验证异常: {e}")
                    return False
        
        return True
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值"""
        if '.' in key:
            parts = key.split('.')
            current = self._raw_config
            for part in parts:
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    return default
            return current
        return self._raw_config.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """设置配置值"""
        if not self._validate_value(key, value):
            raise ValueError(f"配置值 '{value}' 对于键 '{key}' 无效")
        
        if '.' in key:
            parts = key.split('.')
            current = self._raw_config
            for part in parts[:-1]:
                if part not in current:
                    current[part] = {}
                current = current[part]
            current[parts[-1]] = value
        else:
            self._raw_config[key] = value
        
        logger.info(f"[配置管理器] 设置配置: {key} = {value}")
    
    def get_nested_manager(self, key: str) -> Optional['ConfigManager']:
        """获取嵌套配置的管理器"""
        value = self.get(key)
        if isinstance(value, dict):
            return ConfigManager(value, parent=self)
        return None
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return self._raw_config.copy()


# ============================================
# 7. 配置代理（修复验证器传递问题）
# ============================================
class ConfigProxy(DynamicProxyBase):
    """
    配置代理类
    
    核心改进：
    1. 嵌套配置共享验证器
    2. 严格的类型校验和范围校验
    3. 优雅的链式访问
    """
    
    def __init__(self, config_manager: ConfigManager):
        super().__init__(config_manager)
        self.add_before_hook(self._log_before)
    
    def _log_before(self, operation: str, *args, **kwargs) -> None:
        """前置日志"""
        if operation in ('get', 'set', 'del') and args:
            name = args[0]
            if operation == 'set':
                value = args[1] if len(args) > 1 else None
                logger.info(f"[配置代理] 前置: {operation} {name} = {value}")
            else:
                logger.info(f"[配置代理] 前置: {operation} {name}")
    
    def __getattr__(self, name: str) -> Any:
        """重写 __getattr__，实现优雅的配置访问"""
        target = object.__getattribute__(self, '_target')
        
        logger.info(f"[配置代理] 访问配置: {name}")
        
        if name in ['get', 'set', 'to_dict', 'add_validator', 'get_nested_manager']:
            return getattr(target, name)
        
        value = target.get(name)
        
        if isinstance(value, dict):
            logger.info(f"[配置代理] 创建嵌套配置代理: {name}")
            nested_manager = target.get_nested_manager(name)
            if nested_manager:
                nested_proxy = ConfigProxy(nested_manager)
                validators = object.__getattribute__(self, '_validators')
                for key, validator in validators.items():
                    nested_proxy.add_validator(key, validator)
                return nested_proxy
        
        return value


# ============================================
# 8. 预定义验证器
# ============================================
class Validators:
    """预定义验证器集合"""
    
    @staticmethod
    def type_check(expected_type: Type) -> Callable[[Any], bool]:
        """类型检查验证器"""
        def validator(value: Any) -> bool:
            result = isinstance(value, expected_type)
            if not result:
                logger.warning(f"[验证器] 类型检查失败: 期望 {expected_type}, 实际 {type(value)}")
            return result
        return validator
    
    @staticmethod
    def int_range(min_val: int, max_val: int) -> Callable[[Any], bool]:
        """整数范围验证器"""
        def validator(value: Any) -> bool:
            if not isinstance(value, int):
                logger.warning(f"[验证器] 不是整数: {value}")
                return False
            result = min_val <= value <= max_val
            if not result:
                logger.warning(f"[验证器] 超出范围: {value} (期望 {min_val}-{max_val})")
            return result
        return validator
    
    @staticmethod
    def string_choices(*choices: str) -> Callable[[Any], bool]:
        """字符串选项验证器"""
        def validator(value: Any) -> bool:
            if not isinstance(value, str):
                logger.warning(f"[验证器] 不是字符串: {value}")
                return False
            result = value in choices
            if not result:
                logger.warning(f"[验证器] 不在选项中: {value} (可选: {choices})")
            return result
        return validator
    
    @staticmethod
    def not_none() -> Callable[[Any], bool]:
        """非空验证器"""
        def validator(value: Any) -> bool:
            result = value is not None
            if not result:
                logger.warning(f"[验证器] 值为 None")
            return result
        return validator
    
    @staticmethod
    def chain(*validators: Callable[[Any], bool]) -> Callable[[Any], bool]:
        """链式验证器"""
        def validator(value: Any) -> bool:
            for v in validators:
                if not v(value):
                    return False
            return True
        return validator


# ============================================
# 9. 完整的 Demo 程序
# ============================================
def demo_attribute_hooks():
    """
    Demo 1: 三大属性钩子完整演示
    展示 __getattr__、__setattr__、__delattr__ 的统一拦截
    """
    print("\n" + "="*70)
    print("Demo 1: 三大属性钩子完整演示")
    print("="*70)
    
    obj = AttributeHookBase()
    
    print("\n--- 测试 __setattr__（设置属性）---")
    obj.name = "张三"
    obj.age = 25
    obj.email = "zhangsan@example.com"
    print(f"当前属性: {obj.get_all_attrs()}")
    
    print("\n--- 测试 __getattr__（获取属性）---")
    print(f"姓名: {obj.name}")
    print(f"年龄: {obj.age}")
    print(f"邮箱: {obj.email}")
    
    print("\n--- 测试 __delattr__（删除属性）---")
    print(f"删除前: {obj.get_all_attrs()}")
    del obj.email
    print(f"删除后: {obj.get_all_attrs()}")
    
    try:
        print(obj.email)
    except AttributeError as e:
        print(f"访问已删除属性: {e} (预期)")
    
    print("\n--- 测试权限控制 ---")
    obj.set_read_only('name')
    
    try:
        obj.name = "李四"
    except AttributeError as e:
        print(f"修改只读属性被拒绝: {e} (预期)")
    
    obj2 = AttributeHookBase()
    obj2.set_allowed_attrs('id', 'name', 'email')
    
    try:
        obj2.password = "secret"
    except AttributeError as e:
        print(f"设置非白名单属性被拒绝: {e} (预期)")
    
    print("\n--- 访问日志 ---")
    for log in obj.get_access_log()[-8:]:
        op = log['operation']
        attr = log['attribute']
        val = log.get('value')
        if val is not None:
            print(f"  - {op}: {attr} = {val}")
        else:
            print(f"  - {op}: {attr}")


def demo_getattr_vs_getattribute():
    """
    Demo 2: __getattr__ vs __getattribute__ 对比演示
    清晰展示两者的使用场景、性能与风险差异
    """
    print("\n" + "="*70)
    print("Demo 2: __getattr__ vs __getattribute__ 对比演示")
    print("="*70)
    
    print("\n" + "-"*70)
    print("第一部分：__getattr__ 演示（只拦截不存在的属性）")
    print("-"*70)
    
    print("\n1. 创建对比演示对象")
    obj = GetAttrVsGetAttribute()
    print(f"对象已创建，existing_attr = {obj.existing_attr}")
    
    print("\n2. 访问已存在的属性（不会触发 __getattr__）")
    print(f"访问 existing_attr: {obj.existing_attr}")
    print("注意：__getattribute__ 被调用了，但 __getattr__ 没有被调用")
    
    print("\n3. 访问不存在的属性（会触发 __getattr__）")
    print(f"访问 lazy_attr: {obj.lazy_attr}")
    print("注意：__getattribute__ 先被调用，然后调用 __getattr__")
    
    print("\n" + "-"*70)
    print("第二部分：__getattribute__ 演示（拦截所有属性访问）")
    print("-"*70)
    
    print("\n1. 创建 __getattribute__ 演示对象")
    obj2 = GetAttributeDemo()
    print(f"初始访问次数: {obj2.get_access_count()}")
    
    print("\n2. 设置属性并访问")
    obj2.name = "测试"
    obj2.value = 100
    
    print(f"\n访问 name: {obj2.name}")
    print(f"访问 value: {obj2.value}")
    print(f"当前访问次数: {obj2.get_access_count()}")
    
    print("\n3. 尝试访问不存在的属性")
    try:
        print(obj2.nonexistent)
    except AttributeError as e:
        print(f"访问不存在属性: {e}")
    
    print(f"最终访问次数: {obj2.get_access_count()}")
    
    print("\n" + "-"*70)
    print("第三部分：关键差异总结")
    print("-"*70)
    
    print("""
┌─────────────────────────────────────────────────────────────────┐
│                    __getattr__ vs __getattribute__               │
├──────────────────┬──────────────────┬────────────────────────────┤
│     特性         │   __getattr__    │     __getattribute__       │
├──────────────────┼──────────────────┼────────────────────────────┤
│ 调用时机         │ 属性不存在时     │ 访问任何属性时             │
│ 性能影响         │ 低（只调用一次） │ 高（每次访问都调用）       │
│ 递归风险         │ 较低             │ 极高（必须使用 object 方法）│
│ 适用场景         │ 懒加载、默认值   │ AOP、全拦截、复杂控制       │
│ 实现难度         │ 简单             │ 复杂                       │
└──────────────────┴──────────────────┴────────────────────────────┘

最佳实践：
1. 优先使用 __getattr__，只有在必要时才使用 __getattribute__
2. 使用 __getattribute__ 时，必须使用 object.__getattribute__ 访问内部属性
3. __getattribute__ 会显著影响性能，谨慎使用
4. 如果只需要处理不存在的属性，使用 __getattr__
    """)


def demo_lazy_loading():
    """
    Demo 3: 懒加载完整演示
    展示属性首次访问时才初始化的功能
    """
    print("\n" + "="*70)
    print("Demo 3: 懒加载完整演示")
    print("="*70)
    
    class LazyObject(LazyLoadMixin, AttributeHookBase):
        def __init__(self):
            super().__init__()
            self.register_lazy_loader('expensive_data', self._load_expensive_data)
            self.register_lazy_loader('database_connection', self._load_database_connection)
            self.register_lazy_loader('remote_api_data', self._load_remote_api_data)
        
        def _load_expensive_data(self) -> str:
            logger.info("[懒加载] 正在加载耗时的数据...")
            time.sleep(0.5)
            return "这是加载后的耗时数据内容（加载时间: 0.5秒）"
        
        def _load_database_connection(self) -> Dict:
            logger.info("[懒加载] 正在建立数据库连接...")
            time.sleep(0.3)
            return {
                'host': 'localhost',
                'port': 5432,
                'database': 'mydb',
                'connected': True,
                'load_time': '0.3秒'
            }
        
        def _load_remote_api_data(self) -> List:
            logger.info("[懒加载] 正在调用远程 API...")
            time.sleep(0.4)
            return [
                {'id': 1, 'name': 'item1', 'load_time': '0.4秒'},
                {'id': 2, 'name': 'item2'},
                {'id': 3, 'name': 'item3'}
            ]
    
    print("\n--- 创建懒加载对象 ---")
    lazy_obj = LazyObject()
    print(f"初始状态下的属性: {lazy_obj.get_all_attrs()}")
    print(f"注意：此时没有任何属性被加载")
    
    print("\n--- 首次访问懒加载属性 ---")
    print("访问 expensive_data...")
    start_time = time.time()
    expensive_data = lazy_obj.expensive_data
    load_time = time.time() - start_time
    print(f"expensive_data 值: {expensive_data}")
    print(f"实际加载耗时: {load_time:.3f} 秒")
    
    print("\n--- 再次访问懒加载属性（使用缓存）---")
    print("再次访问 expensive_data...")
    start_time = time.time()
    expensive_data_again = lazy_obj.expensive_data
    load_time_again = time.time() - start_time
    print(f"expensive_data 值: {expensive_data_again}")
    print(f"实际加载耗时: {load_time_again:.3f} 秒（几乎为0，因为使用了缓存）")
    
    print("\n--- 访问其他懒加载属性 ---")
    print("\n访问 database_connection...")
    start_time = time.time()
    db_conn = lazy_obj.database_connection
    load_time = time.time() - start_time
    print(f"数据库连接: {db_conn}")
    print(f"加载耗时: {load_time:.3f} 秒")
    
    print("\n访问 remote_api_data...")
    start_time = time.time()
    api_data = lazy_obj.remote_api_data
    load_time = time.time() - start_time
    print(f"API 数据: {api_data}")
    print(f"加载耗时: {load_time:.3f} 秒")
    
    print("\n--- 最终状态 ---")
    print(f"已加载的属性: {list(lazy_obj.get_all_attrs().keys())}")
    
    print("""
懒加载优势总结：
1. 延迟初始化：只在需要时才加载，提高启动速度
2. 避免资源浪费：不会加载不需要的资源
3. 自动缓存：加载后的值会被缓存，后续访问不需要重新加载
4. 透明使用：用户感觉不到是懒加载，使用方式与普通属性相同
    """)


def demo_dynamic_proxy():
    """
    Demo 4: 通用动态代理演示
    展示方法拦截、属性拦截、AOP 钩子
    """
    print("\n" + "="*70)
    print("Demo 4: 通用动态代理演示")
    print("="*70)
    
    class UserService:
        def __init__(self):
            self.users = []
        
        def add_user(self, name: str, age: int) -> Dict:
            user = {'id': len(self.users) + 1, 'name': name, 'age': age}
            self.users.append(user)
            return user
        
        def get_user(self, user_id: int) -> Optional[Dict]:
            for user in self.users:
                if user['id'] == user_id:
                    return user
            return None
        
        def get_all_users(self) -> List[Dict]:
            return self.users.copy()
    
    print("\n--- 创建服务对象和代理 ---")
    service = UserService()
    proxy = DynamicProxyBase(service)
    
    print("\n--- 添加方法拦截器 ---")
    def intercept_add_user(proxy_obj, target, original_method, args, kwargs):
        logger.info(f"[方法拦截] 调用 add_user: args={args}, kwargs={kwargs}")
        name, age = args
        if not isinstance(name, str) or len(name) == 0:
            raise ValueError("用户名必须是非空字符串")
        if not isinstance(age, int) or age < 0 or age > 150:
            raise ValueError("年龄必须是 0-150 之间的整数")
        result = original_method(*args, **kwargs)
        logger.info(f"[方法拦截] add_user 返回: {result}")
        return result
    
    proxy.add_method_interceptor('add_user', intercept_add_user)
    
    print("\n--- 添加 AOP 钩子 ---")
    def before_hook(operation, *args, **kwargs):
        if operation == 'method':
            method_name = args[0]
            method_args = args[1] if len(args) > 1 else ()
            logger.info(f"[AOP 前置] 调用方法: {method_name}, 参数: {method_args}")
        elif operation in ('get', 'set'):
            attr_name = args[0]
            logger.info(f"[AOP 前置] {operation} 属性: {attr_name}")
    
    def after_hook(operation, *args, **kwargs):
        if operation == 'method':
            method_name = args[0]
            result = args[1] if len(args) > 1 else None
            logger.info(f"[AOP 后置] 方法 {method_name} 返回: {result}")
    
    proxy.add_before_hook(before_hook)
    proxy.add_after_hook(after_hook)
    
    print("\n--- 使用代理调用方法 ---")
    print("\n添加用户:")
    user1 = proxy.add_user("张三", 25)
    print(f"添加用户成功: {user1}")
    
    user2 = proxy.add_user("李四", 30)
    print(f"添加用户成功: {user2}")
    
    print("\n获取所有用户:")
    users = proxy.get_all_users()
    print(f"所有用户: {users}")
    
    print("\n--- 测试方法拦截器的验证功能 ---")
    try:
        proxy.add_user("", -1)
    except ValueError as e:
        print(f"添加无效用户被拒绝: {e} (预期)")
    
    print("\n--- 测试属性访问 ---")
    print(f"直接访问 users 属性: {proxy.users}")
    
    print("\n--- 验证目标对象状态 ---")
    print(f"目标对象的 users: {service.users}")
    
    print("""
动态代理优势总结：
1. 透明访问：用户感觉不到代理的存在，使用方式与原对象相同
2. 方法拦截：可以在方法调用前后添加逻辑
3. 属性拦截：可以拦截属性的访问、设置和删除
4. AOP 支持：通过前置/后置钩子实现横切关注点
5. 低耦合：不需要修改原对象的代码
    """)


def demo_config_validation():
    """
    Demo 5: 配置验证完整演示
    修复之前的验证器失效问题，实现严格的类型校验、范围校验
    """
    print("\n" + "="*70)
    print("Demo 5: 配置验证完整演示")
    print("="*70)
    
    print("\n--- 创建配置数据 ---")
    config_data = {
        'app': {
            'name': 'MyApp',
            'version': '1.0.0',
            'debug': True
        },
        'database': {
            'host': 'localhost',
            'port': 5432,
            'name': 'mydb',
            'credentials': {
                'username': 'admin',
                'password': 'secret'
            }
        },
        'server': {
            'host': '0.0.0.0',
            'port': 8080
        },
        'logging': {
            'level': 'INFO'
        }
    }
    
    print("配置数据:")
    print(json.dumps(config_data, indent=2, ensure_ascii=False))
    
    print("\n--- 创建配置管理器和代理 ---")
    config_manager = ConfigManager(config_data)
    config = ConfigProxy(config_manager)
    
    print("\n--- 添加验证器 ---")
    config.add_validator('debug', Validators.type_check(bool))
    config.add_validator('port', Validators.int_range(1, 65535))
    config.add_validator('level', Validators.string_choices('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'))
    config.add_validator('version', Validators.type_check(str))
    config.add_validator('name', Validators.chain(
        Validators.type_check(str),
        Validators.not_none()
    ))
    
    print("已添加验证器:")
    print("  - debug: 必须是布尔值")
    print("  - port: 必须是 1-65535 之间的整数")
    print("  - level: 必须是 DEBUG/INFO/WARNING/ERROR/CRITICAL 之一")
    print("  - version: 必须是字符串")
    print("  - name: 必须是非空字符串")
    
    print("\n--- 测试正常的配置访问 ---")
    print(f"应用名称: {config.app.name}")
    print(f"应用版本: {config.app.version}")
    print(f"调试模式: {config.app.debug}")
    print(f"数据库主机: {config.database.host}")
    print(f"数据库端口: {config.database.port}")
    print(f"数据库用户名: {config.database.credentials.username}")
    print(f"服务器主机: {config.server.host}")
    print(f"服务器端口: {config.server.port}")
    print(f"日志级别: {config.logging.level}")
    
    print("\n--- 测试有效的配置修改 ---")
    print("设置 debug=False...")
    config.app.debug = False
    print(f"调试模式已更新: {config.app.debug}")
    
    print("\n设置 port=9000...")
    config.server.port = 9000
    print(f"服务器端口已更新: {config.server.port}")
    
    print("\n设置 level='DEBUG'...")
    config.logging.level = 'DEBUG'
    print(f"日志级别已更新: {config.logging.level}")
    
    print("\n--- 测试无效的配置修改（应该被拒绝）---")
    
    print("\n1. 测试类型验证：设置 debug='yes'（应该是布尔值）")
    try:
        config.app.debug = "yes"
        print("设置成功（不应该发生）！")
    except ValueError as e:
        print(f"设置被拒绝（预期）: {e}")
    
    print("\n2. 测试范围验证：设置 port=100000（超出 1-65535 范围）")
    try:
        config.server.port = 100000
        print("设置成功（不应该发生）！")
    except ValueError as e:
        print(f"设置被拒绝（预期）: {e}")
    
    print("\n3. 测试选项验证：设置 level='VERBOSE'（不在选项中）")
    try:
        config.logging.level = 'VERBOSE'
        print("设置成功（不应该发生）！")
    except ValueError as e:
        print(f"设置被拒绝（预期）: {e}")
    
    print("\n4. 测试类型验证：设置 port='8080'（应该是整数）")
    try:
        config.server.port = "8080"
        print("设置成功（不应该发生）！")
    except ValueError as e:
        print(f"设置被拒绝（预期）: {e}")
    
    print("\n--- 最终配置状态 ---")
    print(f"调试模式: {config.app.debug}")
    print(f"服务器端口: {config.server.port}")
    print(f"日志级别: {config.logging.level}")
    
    print("""
配置验证优势总结：
1. 严格验证：所有修改都会经过验证，无效值直接抛出异常
2. 类型安全：确保配置值的类型正确
3. 范围限制：确保数值在合理范围内
4. 选项限制：确保字符串在允许的选项中
5. 链式验证：支持多个验证器组合
6. 嵌套支持：嵌套配置也能正确应用验证器（修复了之前的问题）
    """)


def demo_orm_proxy():
    """
    Demo 6: ORM 动态代理演示
    展示延迟加载关联数据
    """
    print("\n" + "="*70)
    print("Demo 6: ORM 动态代理演示")
    print("="*70)
    
    @dataclass
    class UserEntity:
        id: int
        username: str
        email: str
        _profile_loaded: bool = False
        _posts_loaded: bool = False
        
        def get_profile(self) -> Dict:
            raise NotImplementedError("此方法应该被代理拦截")
        
        def get_posts(self) -> List:
            raise NotImplementedError("此方法应该被代理拦截")
    
    print("\n--- 创建用户实体 ---")
    user = UserEntity(
        id=1,
        username="john_doe",
        email="john@example.com"
    )
    print(f"用户实体: id={user.id}, username={user.username}")
    print(f"profile_loaded: {user._profile_loaded}")
    print(f"posts_loaded: {user._posts_loaded}")
    
    print("\n--- 创建 ORM 代理 ---")
    proxy = DynamicProxyBase(user)
    
    def intercept_get_profile(proxy_obj, target, original_method, args, kwargs):
        if not target._profile_loaded:
            logger.info("[ORM 代理] 延迟加载用户 profile...")
            time.sleep(0.3)
            target._profile_data = {
                'age': 28,
                'location': '北京',
                'bio': 'Python 开发者，热爱开源'
            }
            target._profile_loaded = True
        return target._profile_data
    
    def intercept_get_posts(proxy_obj, target, original_method, args, kwargs):
        if not target._posts_loaded:
            logger.info("[ORM 代理] 延迟加载用户 posts...")
            time.sleep(0.2)
            target._posts_data = [
                {'id': 1, 'title': 'Python 入门指南', 'content': 'Python 基础语法...'},
                {'id': 2, 'title': '魔法方法详解', 'content': '__getattr__ 与 __getattribute__...'},
                {'id': 3, 'title': '设计模式实践', 'content': '代理模式应用...'}
            ]
            target._posts_loaded = True
        return target._posts_data
    
    proxy.add_method_interceptor('get_profile', intercept_get_profile)
    proxy.add_method_interceptor('get_posts', intercept_get_posts)
    
    print("\n--- 访问基础属性（直接访问，不触发延迟加载）---")
    print(f"用户名: {proxy.username}")
    print(f"邮箱: {proxy.email}")
    print(f"profile_loaded: {user._profile_loaded} (仍然为 False)")
    print(f"posts_loaded: {user._posts_loaded} (仍然为 False)")
    
    print("\n--- 访问关联数据（触发延迟加载）---")
    print("通过方法访问 profile...")
    start_time = time.time()
    profile = proxy.get_profile()
    load_time = time.time() - start_time
    print(f"Profile: {profile}")
    print(f"加载耗时: {load_time:.3f} 秒")
    print(f"profile_loaded: {user._profile_loaded} (现在为 True)")
    
    print("\n再次访问 profile（使用缓存）...")
    start_time = time.time()
    profile_again = proxy.get_profile()
    load_time_again = time.time() - start_time
    print(f"Profile: {profile_again}")
    print(f"加载耗时: {load_time_again:.3f} 秒（更快，因为使用了缓存）")
    
    print("\n--- 访问 posts ---")
    print("通过方法访问 posts...")
    start_time = time.time()
    posts = proxy.get_posts()
    load_time = time.time() - start_time
    print(f"Posts 数量: {len(posts)}")
    for post in posts:
        print(f"  - {post['title']}")
    print(f"加载耗时: {load_time:.3f} 秒")
    print(f"posts_loaded: {user._posts_loaded} (现在为 True)")
    
    print("""
ORM 代理优势总结：
1. 延迟加载：只在需要时才加载关联数据，提高查询性能
2. 透明访问：用户感觉不到是懒加载，使用方式与普通属性相同
3. 自动缓存：加载后的数据会被缓存，后续访问不需要重新查询
4. 降低耦合：不需要修改实体类的代码，通过代理实现额外功能
5. 灵活配置：可以根据需要配置不同的加载策略
    """)


def main():
    """
    主函数：运行所有 Demo
    """
    print("="*70)
    print("Python 魔法方法 __getattr__ / __setattr__ / __delattr__ 实战演示")
    print("="*70)
    print(f"当前时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    demo_attribute_hooks()
    demo_getattr_vs_getattribute()
    demo_lazy_loading()
    demo_dynamic_proxy()
    demo_config_validation()
    demo_orm_proxy()
    
    print("\n" + "="*70)
    print("所有 Demo 运行完成！")
    print("="*70)
    print("""
=================================================================
                        最终总结
=================================================================

一、三大属性钩子完整实现
-------------------------
1. __getattr__: 当访问不存在的属性时调用
   - 只调用一次，性能好
   - 适合懒加载、默认值、动态属性生成
   
2. __setattr__: 当设置属性时调用
   - 拦截所有属性设置
   - 适合验证、权限控制、日志记录
   
3. __delattr__: 当删除属性时调用
   - 拦截所有属性删除
   - 适合权限控制、清理逻辑

二、__getattr__ vs __getattribute__ 关键差异
---------------------------------------------
┌──────────────────┬──────────────────┬────────────────────────────┐
│     特性         │   __getattr__    │     __getattribute__       │
├──────────────────┼──────────────────┼────────────────────────────┤
│ 调用时机         │ 属性不存在时     │ 访问任何属性时             │
│ 性能影响         │ 低               │ 高                         │
│ 递归风险         │ 较低             │ 极高                       │
│ 适用场景         │ 懒加载、默认值   │ AOP、全拦截、复杂控制       │
└──────────────────┴──────────────────┴────────────────────────────┘

三、通用动态代理基类设计
-------------------------
1. 低耦合：不依赖具体实现，可代理任何对象
2. 可扩展：支持插件式的拦截器
3. 功能丰富：
   - 方法拦截：在方法调用前后添加逻辑
   - 属性拦截：拦截属性的访问、设置和删除
   - AOP 支持：通过前置/后置钩子实现横切关注点
   - 懒加载：支持属性延迟初始化
   - 权限控制：支持只读属性和白名单
   - 验证器：支持类型、范围、选项验证

四、配置验证修复（关键改进）
------------------------------
1. 验证器支持嵌套路径（如 'app.debug'）
2. 嵌套配置通过父引用共享验证器
3. 严格的类型校验、范围校验、选项校验
4. 无效值直接抛出异常，拒绝写入

五、应用场景
--------------
1. ORM 实体代理：延迟加载关联数据
2. 配置对象：优雅的链式访问 + 严格验证
3. API 封装：自动处理 API 调用和错误处理
4. AOP 编程：通过代理实现横切关注点
5. 懒加载：延迟初始化耗时资源

六、最佳实践
--------------
1. 优先使用 __getattr__，只有必要时才用 __getattribute__
2. 使用 object.__setattr__ 和 object.__getattribute__ 避免无限递归
3. 将内部属性和用户数据分开存储
4. 为内部属性使用下划线前缀
5. 设计通用基类，通过组合和继承实现功能扩展
=================================================================
    """)


if __name__ == "__main__":
    main()
