#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Python 魔法方法 __getattr__ 与 __setattr__ 实战应用
实现动态属性拦截、懒加载、动态代理模式

核心知识点：
1. __getattr__: 当访问不存在的属性时调用
2. __setattr__: 当设置属性时调用（无论属性是否存在）
3. __getattribute__: 访问任何属性时都会调用（谨慎使用）
4. 避免无限递归：使用 object.__setattr__ 或 object.__getattribute__
"""

import logging
import time
from typing import Any, Callable, Dict, List, Optional, Set, Union
from dataclasses import dataclass
from functools import wraps

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================
# 1. 基础属性拦截类（日志记录 + 权限控制）
# ============================================
class AttributeInterceptor:
    """
    基础属性拦截器
    使用 __getattr__ 和 __setattr__ 实现统一的属性访问控制
    
    核心设计：
    - 使用 object.__setattr__ 和 object.__getattribute__ 避免无限递归
    - 分离存储：_internal_attrs 存储内部属性，_data 存储用户数据
    """
    
    def __init__(self, read_only_attrs: Optional[Set[str]] = None,
                 allowed_attrs: Optional[Set[str]] = None):
        """
        初始化属性拦截器
        
        Args:
            read_only_attrs: 只读属性集合，这些属性一旦设置就不能修改
            allowed_attrs: 允许访问的属性集合，如果为 None 则允许所有属性
        """
        # 使用 object.__setattr__ 避免触发自定义的 __setattr__
        object.__setattr__(self, '_internal_attrs', {
            'read_only_attrs': read_only_attrs or set(),
            'allowed_attrs': allowed_attrs,
            'initialized': True
        })
        object.__setattr__(self, '_data', {})  # 存储用户数据
        object.__setattr__(self, '_access_log', [])  # 属性访问日志
        
    def __getattr__(self, name: str) -> Any:
        """
        当访问不存在的属性时调用
        注意：如果属性存在，__getattr__ 不会被调用
        
        Args:
            name: 属性名
            
        Returns:
            属性值
            
        Raises:
            AttributeError: 如果属性不允许访问或不存在
        """
        # 记录访问日志
        access_info = {
            'operation': 'get',
            'attribute': name,
            'timestamp': time.time()
        }
        internal = object.__getattribute__(self, '_internal_attrs')
        access_log = object.__getattribute__(self, '_access_log')
        access_log.append(access_info)
        
        logger.info(f"[__getattr__] 尝试访问属性: {name}")
        
        # 检查权限
        allowed_attrs = internal.get('allowed_attrs')
        if allowed_attrs is not None and name not in allowed_attrs:
            logger.warning(f"[权限拒绝] 不允许访问属性: {name}")
            raise AttributeError(f"权限不足，无法访问属性: {name}")
        
        # 尝试从 _data 中获取
        data = object.__getattribute__(self, '_data')
        if name in data:
            value = data[name]
            logger.info(f"[__getattr__] 返回属性 {name} 的值: {value}")
            return value
        
        # 属性不存在
        logger.error(f"[__getattr__] 属性不存在: {name}")
        raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def __setattr__(self, name: str, value: Any) -> None:
        """
        当设置属性时调用
        注意：__setattr__ 会拦截所有属性设置，包括已存在的属性
        
        Args:
            name: 属性名
            value: 属性值
            
        Raises:
            AttributeError: 如果属性是只读的或不允许修改
        """
        # 首先检查是否是内部属性（以 _ 开头）
        if name.startswith('_'):
            # 内部属性直接设置，不做日志记录
            object.__setattr__(self, name, value)
            return
        
        # 记录设置日志
        access_info = {
            'operation': 'set',
            'attribute': name,
            'value': value,
            'timestamp': time.time()
        }
        access_log = object.__getattribute__(self, '_access_log')
        access_log.append(access_info)
        
        logger.info(f"[__setattr__] 尝试设置属性: {name} = {value}")
        
        # 检查权限
        internal = object.__getattribute__(self, '_internal_attrs')
        read_only_attrs = internal.get('read_only_attrs', set())
        
        # 检查是否是只读属性（且已经存在）
        data = object.__getattribute__(self, '_data')
        if name in read_only_attrs and name in data:
            logger.warning(f"[权限拒绝] 属性 {name} 是只读的，无法修改")
            raise AttributeError(f"属性 '{name}' 是只读的，无法修改")
        
        # 检查是否允许设置此属性
        allowed_attrs = internal.get('allowed_attrs')
        if allowed_attrs is not None and name not in allowed_attrs:
            logger.warning(f"[权限拒绝] 不允许设置属性: {name}")
            raise AttributeError(f"权限不足，无法设置属性: {name}")
        
        # 设置属性值到 _data
        data[name] = value
        logger.info(f"[__setattr__] 属性 {name} 已设置为: {value}")
    
    def __delattr__(self, name: str) -> None:
        """
        删除属性时调用
        """
        if name.startswith('_'):
            object.__delattr__(self, name)
            return
        
        logger.info(f"[__delattr__] 尝试删除属性: {name}")
        
        internal = object.__getattribute__(self, '_internal_attrs')
        read_only_attrs = internal.get('read_only_attrs', set())
        
        if name in read_only_attrs:
            logger.warning(f"[权限拒绝] 无法删除只读属性: {name}")
            raise AttributeError(f"无法删除只读属性: {name}")
        
        data = object.__getattribute__(self, '_data')
        if name in data:
            del data[name]
            logger.info(f"[__delattr__] 属性 {name} 已删除")
        else:
            raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def get_access_log(self) -> List[Dict]:
        """获取属性访问日志"""
        return object.__getattribute__(self, '_access_log')
    
    def get_all_attrs(self) -> Dict:
        """获取所有用户属性"""
        return object.__getattribute__(self, '_data').copy()


# ============================================
# 2. 懒加载属性实现
# ============================================
class LazyLoadMixin:
    """
    懒加载混合类
    实现属性首次访问时才初始化的功能
    
    使用方式：
    1. 在类中定义 _lazy_loaders 字典，存储属性名到加载函数的映射
    2. 当访问这些属性时，会自动调用加载函数初始化
    """
    
    def __getattr__(self, name: str) -> Any:
        """
        当访问不存在的属性时，检查是否是懒加载属性
        """
        # 首先检查 _data 中是否已经有这个属性（已经加载过）
        data = object.__getattribute__(self, '_data')
        if name in data:
            logger.info(f"[懒加载] 从缓存返回属性: {name}")
            return data[name]
        
        # 检查是否有懒加载器
        lazy_loaders = object.__getattribute__(self, '_lazy_loaders')
        
        if name in lazy_loaders:
            logger.info(f"[懒加载] 开始初始化属性: {name}")
            
            # 调用加载函数
            loader_func = lazy_loaders[name]
            try:
                value = loader_func()
            except Exception as e:
                logger.error(f"[懒加载] 初始化属性 {name} 失败: {e}")
                raise
            
            # 存储加载后的值（使用 object.__setattr__ 避免触发 __setattr__）
            data = object.__getattribute__(self, '_data')
            data[name] = value
            
            logger.info(f"[懒加载] 属性 {name} 初始化完成，值为: {value}")
            return value
        
        # 如果不是懒加载属性，抛出 AttributeError
        # 注意：这里不调用 super().__getattr__，因为可能没有父类实现
        raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")


class LazyLoadExample(LazyLoadMixin, AttributeInterceptor):
    """
    懒加载示例类
    继承懒加载混合类和属性拦截器
    """
    
    def __init__(self):
        # 先初始化父类
        super().__init__()
        
        # 定义懒加载器：属性名 -> 加载函数
        object.__setattr__(self, '_lazy_loaders', {
            'expensive_data': self._load_expensive_data,
            'database_connection': self._load_database_connection,
            'remote_api_data': self._load_remote_api_data
        })
    
    def _load_expensive_data(self) -> str:
        """模拟加载耗时的数据"""
        logger.info("[模拟] 正在加载耗时的数据...")
        time.sleep(0.5)  # 模拟耗时操作
        return "这是加载后的耗时数据内容"
    
    def _load_database_connection(self) -> Dict:
        """模拟建立数据库连接"""
        logger.info("[模拟] 正在建立数据库连接...")
        time.sleep(0.3)  # 模拟耗时操作
        return {
            'host': 'localhost',
            'port': 5432,
            'database': 'mydb',
            'connected': True
        }
    
    def _load_remote_api_data(self) -> List:
        """模拟调用远程 API"""
        logger.info("[模拟] 正在调用远程 API...")
        time.sleep(0.4)  # 模拟耗时操作
        return [
            {'id': 1, 'name': 'item1'},
            {'id': 2, 'name': 'item2'},
            {'id': 3, 'name': 'item3'}
        ]


# ============================================
# 3. 动态代理模式实现
# ============================================
class DynamicProxy:
    """
    动态代理类
    可以代理任何对象，实现方法拦截和属性拦截
    
    应用场景：
    - ORM 实体代理：延迟加载数据库字段
    - 配置对象代理：动态读取配置文件
    - API 封装代理：自动处理 API 调用
    """
    
    def __init__(self, target: Any, 
                 method_interceptors: Optional[Dict[str, Callable]] = None,
                 attribute_interceptors: Optional[Dict[str, Callable]] = None):
        """
        初始化动态代理
        
        Args:
            target: 被代理的目标对象
            method_interceptors: 方法拦截器字典 {方法名: 拦截函数}
            attribute_interceptors: 属性拦截器字典 {属性名: 拦截函数}
        """
        object.__setattr__(self, '_target', target)
        object.__setattr__(self, '_method_interceptors', method_interceptors or {})
        object.__setattr__(self, '_attribute_interceptors', attribute_interceptors or {})
        object.__setattr__(self, '_proxy_data', {})  # 代理对象自己的数据
    
    def __getattr__(self, name: str) -> Any:
        """
        拦截属性访问
        """
        target = object.__getattribute__(self, '_target')
        attr_interceptors = object.__getattribute__(self, '_attribute_interceptors')
        proxy_data = object.__getattribute__(self, '_proxy_data')
        
        logger.info(f"[动态代理] 尝试访问属性/方法: {name}")
        
        # 检查是否有属性拦截器
        if name in attr_interceptors:
            logger.info(f"[动态代理] 使用属性拦截器处理: {name}")
            return attr_interceptors[name](self, 'get', name, None)
        
        # 检查代理对象自己的数据
        if name in proxy_data:
            logger.info(f"[动态代理] 从代理数据返回: {name}")
            return proxy_data[name]
        
        # 尝试从目标对象获取
        try:
            attr = getattr(target, name)
            # 如果是方法，检查是否有方法拦截器
            if callable(attr):
                method_interceptors = object.__getattribute__(self, '_method_interceptors')
                if name in method_interceptors:
                    logger.info(f"[动态代理] 包装方法: {name}")
                    # 返回包装后的方法
                    @wraps(attr)
                    def wrapped(*args, **kwargs):
                        interceptor = method_interceptors[name]
                        return interceptor(self, target, attr, args, kwargs)
                    return wrapped
            
            logger.info(f"[动态代理] 从目标对象返回: {name}")
            return attr
        except AttributeError:
            raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def __setattr__(self, name: str, value: Any) -> None:
        """
        拦截属性设置
        """
        if name.startswith('_'):
            object.__setattr__(self, name, value)
            return
        
        target = object.__getattribute__(self, '_target')
        attr_interceptors = object.__getattribute__(self, '_attribute_interceptors')
        proxy_data = object.__getattribute__(self, '_proxy_data')
        
        logger.info(f"[动态代理] 尝试设置属性: {name} = {value}")
        
        # 检查是否有属性拦截器
        if name in attr_interceptors:
            logger.info(f"[动态代理] 使用属性拦截器处理设置: {name}")
            attr_interceptors[name](self, 'set', name, value)
            return
        
        # 检查目标对象是否有此属性
        try:
            getattr(target, name)
            # 如果目标对象有此属性，设置到目标对象
            setattr(target, name, value)
            logger.info(f"[动态代理] 属性已设置到目标对象: {name} = {value}")
        except AttributeError:
            # 如果目标对象没有此属性，存储到代理数据
            proxy_data[name] = value
            logger.info(f"[动态代理] 属性已存储到代理数据: {name} = {value}")
    
    def __delattr__(self, name: str) -> None:
        """
        拦截属性删除
        """
        if name.startswith('_'):
            object.__delattr__(self, name)
            return
        
        target = object.__getattribute__(self, '_target')
        proxy_data = object.__getattribute__(self, '_proxy_data')
        
        logger.info(f"[动态代理] 尝试删除属性: {name}")
        
        # 先尝试删除代理数据
        if name in proxy_data:
            del proxy_data[name]
            logger.info(f"[动态代理] 已从代理数据删除属性: {name}")
            return
        
        # 再尝试删除目标对象的属性
        try:
            delattr(target, name)
            logger.info(f"[动态代理] 已从目标对象删除属性: {name}")
        except AttributeError:
            raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}'")
    
    def get_target(self) -> Any:
        """获取被代理的目标对象"""
        return object.__getattribute__(self, '_target')


# ============================================
# 4. ORM 实体代理示例
# ============================================
@dataclass
class UserEntity:
    """用户实体类（模拟 ORM 实体）"""
    id: int
    username: str
    email: str
    _profile_loaded: bool = False
    _posts_loaded: bool = False
    
    def get_profile(self) -> Dict:
        """获取用户 profile（占位方法，会被代理拦截）"""
        raise NotImplementedError("此方法应该被代理拦截")
    
    def get_posts(self) -> List:
        """获取用户 posts（占位方法，会被代理拦截）"""
        raise NotImplementedError("此方法应该被代理拦截")


class ORMProxy(DynamicProxy):
    """
    ORM 代理类
    实现延迟加载关联数据
    """
    
    def __init__(self, entity: UserEntity):
        # 先初始化父类，设置 _target
        super().__init__(entity, {}, {})
        
        # 然后设置拦截器（此时 self._target 已经存在）
        method_interceptors = {
            'get_profile': self._intercept_get_profile,
            'get_posts': self._intercept_get_posts
        }
        
        attribute_interceptors = {
            'profile': self._intercept_profile_attr,
            'posts': self._intercept_posts_attr
        }
        
        # 更新拦截器
        object.__setattr__(self, '_method_interceptors', method_interceptors)
        object.__setattr__(self, '_attribute_interceptors', attribute_interceptors)
    
    def _intercept_get_profile(self, proxy: DynamicProxy, target: UserEntity, 
                                original_method: Callable, args: tuple, kwargs: dict) -> Any:
        """拦截 get_profile 方法，实现延迟加载"""
        if not target._profile_loaded:
            logger.info("[ORM 代理] 延迟加载用户 profile...")
            time.sleep(0.3)  # 模拟数据库查询
            target._profile_data = {
                'age': 28,
                'location': '北京',
                'bio': 'Python 开发者'
            }
            target._profile_loaded = True
        
        return target._profile_data
    
    def _intercept_get_posts(self, proxy: DynamicProxy, target: UserEntity,
                              original_method: Callable, args: tuple, kwargs: dict) -> Any:
        """拦截 get_posts 方法，实现延迟加载"""
        if not target._posts_loaded:
            logger.info("[ORM 代理] 延迟加载用户 posts...")
            time.sleep(0.2)  # 模拟数据库查询
            target._posts_data = [
                {'id': 1, 'title': 'Python 入门指南', 'content': '...'},
                {'id': 2, 'title': '魔法方法详解', 'content': '...'}
            ]
            target._posts_loaded = True
        
        return target._posts_data
    
    def _intercept_profile_attr(self, proxy: DynamicProxy, operation: str, 
                                  name: str, value: Any) -> Any:
        """拦截 profile 属性访问"""
        target = proxy.get_target()
        if operation == 'get':
            if not target._profile_loaded:
                logger.info("[ORM 代理] 通过属性访问延迟加载 profile...")
                time.sleep(0.3)
                target._profile_data = {
                    'age': 28,
                    'location': '北京',
                    'bio': 'Python 开发者'
                }
                target._profile_loaded = True
            return target._profile_data
        elif operation == 'set':
            target._profile_data = value
            target._profile_loaded = True
            logger.info(f"[ORM 代理] 设置 profile 为: {value}")
    
    def _intercept_posts_attr(self, proxy: DynamicProxy, operation: str, 
                               name: str, value: Any) -> Any:
        """拦截 posts 属性访问"""
        target = proxy.get_target()
        if operation == 'get':
            if not target._posts_loaded:
                logger.info("[ORM 代理] 通过属性访问延迟加载 posts...")
                time.sleep(0.2)
                target._posts_data = [
                    {'id': 1, 'title': 'Python 入门指南', 'content': '...'},
                    {'id': 2, 'title': '魔法方法详解', 'content': '...'}
                ]
                target._posts_loaded = True
            return target._posts_data
        elif operation == 'set':
            target._posts_data = value
            target._posts_loaded = True
            logger.info(f"[ORM 代理] 设置 posts 为: {value}")


# ============================================
# 5. 配置对象代理示例
# ============================================
class ConfigManager:
    """
    配置管理器
    使用动态代理实现配置的动态读取和验证
    """
    
    def __init__(self, config_data: Dict[str, Any]):
        self._raw_config = config_data
        self._validators = {}  # 属性验证器
    
    def add_validator(self, key: str, validator: Callable[[Any], bool]):
        """添加属性验证器"""
        self._validators[key] = validator
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值"""
        return self._raw_config.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """设置配置值"""
        # 验证值
        if key in self._validators:
            if not self._validators[key](value):
                raise ValueError(f"配置值 '{value}' 对于键 '{key}' 无效")
        self._raw_config[key] = value
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return self._raw_config.copy()


class ConfigProxy(DynamicProxy):
    """
    配置代理类
    提供优雅的属性访问方式，自动验证配置值
    """
    
    def __init__(self, config_manager: ConfigManager):
        # 属性拦截器：拦截所有属性访问
        attribute_interceptors = {}
        
        # 方法拦截器
        method_interceptors = {}
        
        super().__init__(config_manager, method_interceptors, attribute_interceptors)
    
    def __getattr__(self, name: str) -> Any:
        """
        重写 __getattr__，实现配置值的优雅访问
        例如: config.database.host 而不是 config.get('database').get('host')
        """
        target = object.__getattribute__(self, '_target')
        proxy_data = object.__getattribute__(self, '_proxy_data')
        
        logger.info(f"[配置代理] 访问配置: {name}")
        
        # 检查是否是嵌套配置
        value = target.get(name)
        
        if isinstance(value, dict):
            # 如果是字典，返回一个新的配置代理
            logger.info(f"[配置代理] 创建嵌套配置代理: {name}")
            nested_manager = ConfigManager(value)
            return ConfigProxy(nested_manager)
        
        return value
    
    def __setattr__(self, name: str, value: Any) -> None:
        """
        重写 __setattr__，实现配置值的优雅设置
        """
        if name.startswith('_'):
            object.__setattr__(self, name, value)
            return
        
        target = object.__getattribute__(self, '_target')
        
        logger.info(f"[配置代理] 设置配置: {name} = {value}")
        
        try:
            target.set(name, value)
            logger.info(f"[配置代理] 配置设置成功: {name} = {value}")
        except ValueError as e:
            logger.error(f"[配置代理] 配置设置失败: {e}")
            raise


# ============================================
# 6. 完整的 Demo 程序
# ============================================
def demo_attribute_interceptor():
    """
    Demo 1: 基础属性拦截器
    展示日志记录、权限控制、只读属性
    """
    print("\n" + "="*60)
    print("Demo 1: 基础属性拦截器")
    print("="*60)
    
    # 创建属性拦截器
    interceptor = AttributeInterceptor(
        read_only_attrs={'id', 'created_at'},
        allowed_attrs={'id', 'name', 'email', 'age', 'created_at'}
    )
    
    print("\n--- 测试正常属性访问 ---")
    # 设置属性
    interceptor.name = "张三"
    interceptor.email = "zhangsan@example.com"
    interceptor.age = 25
    interceptor.id = 1001
    interceptor.created_at = "2026-04-21"
    
    print(f"设置的属性: {interceptor.get_all_attrs()}")
    
    # 访问属性
    print(f"姓名: {interceptor.name}")
    print(f"邮箱: {interceptor.email}")
    print(f"年龄: {interceptor.age}")
    
    print("\n--- 测试权限控制 ---")
    # 尝试访问不允许的属性
    try:
        print(interceptor.password)
    except AttributeError as e:
        print(f"访问拒绝 (预期): {e}")
    
    # 尝试设置不允许的属性
    try:
        interceptor.password = "secret"
    except AttributeError as e:
        print(f"设置拒绝 (预期): {e}")
    
    print("\n--- 测试只读属性 ---")
    # 尝试修改只读属性
    try:
        interceptor.id = 2002
    except AttributeError as e:
        print(f"修改只读属性拒绝 (预期): {e}")
    
    try:
        interceptor.created_at = "2026-04-22"
    except AttributeError as e:
        print(f"修改只读属性拒绝 (预期): {e}")
    
    print("\n--- 访问日志 ---")
    for log in interceptor.get_access_log()[-5:]:  # 显示最后5条
        print(f"  - {log['operation']}: {log.get('attribute', 'N/A')}")


def demo_lazy_loading():
    """
    Demo 2: 懒加载属性
    展示属性首次访问时才初始化
    """
    print("\n" + "="*60)
    print("Demo 2: 懒加载属性")
    print("="*60)
    
    print("\n--- 创建懒加载对象 ---")
    lazy_obj = LazyLoadExample()
    print(f"初始状态下的属性: {lazy_obj.get_all_attrs()}")
    
    print("\n--- 首次访问懒加载属性 ---")
    # 第一次访问，会触发加载
    print("访问 expensive_data...")
    start_time = time.time()
    expensive_data = lazy_obj.expensive_data
    load_time = time.time() - start_time
    print(f"expensive_data 值: {expensive_data}")
    print(f"加载耗时: {load_time:.3f} 秒")
    
    print("\n--- 再次访问懒加载属性 ---")
    # 第二次访问，直接返回已加载的值
    print("再次访问 expensive_data...")
    start_time = time.time()
    expensive_data_again = lazy_obj.expensive_data
    load_time_again = time.time() - start_time
    print(f"expensive_data 值: {expensive_data_again}")
    print(f"加载耗时: {load_time_again:.3f} 秒 (明显更快，因为使用了缓存)")
    
    print("\n--- 访问其他懒加载属性 ---")
    print("访问 database_connection...")
    db_conn = lazy_obj.database_connection
    print(f"数据库连接: {db_conn}")
    
    print("\n访问 remote_api_data...")
    api_data = lazy_obj.remote_api_data
    print(f"API 数据: {api_data}")
    
    print("\n--- 最终状态 ---")
    print(f"已加载的属性: {lazy_obj.get_all_attrs()}")


def demo_orm_proxy():
    """
    Demo 3: ORM 动态代理
    展示延迟加载关联数据
    """
    print("\n" + "="*60)
    print("Demo 3: ORM 动态代理（延迟加载）")
    print("="*60)
    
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
    proxy = ORMProxy(user)
    
    print("\n--- 访问基础属性（直接访问，不触发延迟加载）---")
    print(f"用户名: {proxy.username}")
    print(f"邮箱: {proxy.email}")
    print(f"profile_loaded: {user._profile_loaded} (仍然为 False)")
    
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
    print(f"加载耗时: {load_time_again:.3f} 秒 (更快)")
    
    print("\n--- 通过属性访问关联数据 ---")
    print("通过属性访问 posts...")
    # 注意：这里需要实现属性拦截
    # 让我们先设置 posts 属性的访问方式
    
    # 实际上，我们可以通过方法访问
    print("通过方法访问 posts...")
    posts = proxy.get_posts()
    print(f"Posts 数量: {len(posts)}")
    for post in posts:
        print(f"  - {post['title']}")


def demo_config_proxy():
    """
    Demo 4: 配置对象代理
    展示优雅的配置访问和验证
    """
    print("\n" + "="*60)
    print("Demo 4: 配置对象代理")
    print("="*60)
    
    print("\n--- 创建配置管理器 ---")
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
        }
    }
    
    config_manager = ConfigManager(config_data)
    
    print("\n--- 添加配置验证器 ---")
    # 验证端口号必须是整数且在 1-65535 之间
    config_manager.add_validator('port', lambda x: isinstance(x, int) and 1 <= x <= 65535)
    # 验证 debug 必须是布尔值
    config_manager.add_validator('debug', lambda x: isinstance(x, bool))
    
    print("已添加验证器: port, debug")
    
    print("\n--- 创建配置代理 ---")
    config = ConfigProxy(config_manager)
    
    print("\n--- 优雅的配置访问 ---")
    # 使用属性访问代替字典访问
    print(f"应用名称: {config.app.name}")
    print(f"应用版本: {config.app.version}")
    print(f"调试模式: {config.app.debug}")
    
    print(f"\n数据库主机: {config.database.host}")
    print(f"数据库端口: {config.database.port}")
    print(f"数据库用户名: {config.database.credentials.username}")
    
    print(f"\n服务器主机: {config.server.host}")
    print(f"服务器端口: {config.server.port}")
    
    print("\n--- 测试配置验证 ---")
    # 测试有效的配置值
    try:
        config.app.debug = False
        print("设置 debug=False: 成功")
    except ValueError as e:
        print(f"设置 debug=False: 失败 - {e}")
    
    # 测试无效的配置值
    try:
        config.app.debug = "yes"  # 应该失败，因为不是布尔值
        print("设置 debug='yes': 成功 (不应该发生)")
    except ValueError as e:
        print(f"设置 debug='yes': 失败 - {e} (预期行为)")
    
    # 测试端口验证
    try:
        config.server.port = 9000  # 有效端口
        print("设置 port=9000: 成功")
    except ValueError as e:
        print(f"设置 port=9000: 失败 - {e}")
    
    try:
        config.server.port = 100000  # 无效端口（超过 65535）
        print("设置 port=100000: 成功 (不应该发生)")
    except ValueError as e:
        print(f"设置 port=100000: 失败 - {e} (预期行为)")
    
    print("\n--- 最终配置 ---")
    print(f"调试模式: {config.app.debug}")
    print(f"服务器端口: {config.server.port}")


def demo_common_pitfalls():
    """
    Demo 5: 常见陷阱与解决方案
    展示如何避免 __getattr__ / __setattr__ 无限递归
    """
    print("\n" + "="*60)
    print("Demo 5: 常见陷阱与解决方案")
    print("="*60)
    
    print("\n--- 陷阱 1: __setattr__ 中的无限递归 ---")
    print("错误示例（会导致无限递归）:")
    print("""
    class BadExample:
        def __setattr__(self, name, value):
            self.name = value  # 这会再次调用 __setattr__，导致无限递归
    """)
    
    print("\n正确示例（使用 object.__setattr__）:")
    print("""
    class GoodExample:
        def __setattr__(self, name, value):
            # 使用 object.__setattr__ 避免触发自定义的 __setattr__
            object.__setattr__(self, name, value)
    """)
    
    print("\n--- 陷阱 2: __getattr__ 中的无限递归 ---")
    print("错误示例（会导致无限递归）:")
    print("""
    class BadExample:
        def __getattr__(self, name):
            # 如果 self._data 不存在，会再次调用 __getattr__
            return self._data.get(name)
    """)
    
    print("\n正确示例（使用 object.__getattribute__）:")
    print("""
    class GoodExample:
        def __getattr__(self, name):
            # 使用 object.__getattribute__ 获取 _data
            data = object.__getattribute__(self, '_data')
            return data.get(name)
    """)
    
    print("\n--- 陷阱 3: 混淆 __getattr__ 和 __getattribute__ ---")
    print("__getattr__ vs __getattribute__ 的区别:")
    print("  - __getattr__: 只在属性不存在时调用")
    print("  - __getattribute__: 访问任何属性时都会调用")
    print("  - 通常应该使用 __getattr__，__getattribute__ 更容易导致无限递归")
    
    print("\n--- 最佳实践总结 ---")
    print("1. 始终使用 object.__setattr__ 和 object.__getattribute__ 来访问内部属性")
    print("2. 将内部属性和用户数据分开存储（如 _data 字典）")
    print("3. 优先使用 __getattr__ 而不是 __getattribute__")
    print("4. 为内部属性使用下划线前缀（_internal, _data 等）")
    print("5. 在 __setattr__ 中首先检查是否是内部属性，如果是则直接设置")


def main():
    """
    主函数：运行所有 Demo
    """
    print("="*60)
    print("Python 魔法方法 __getattr__ / __setattr__ 实战演示")
    print("="*60)
    print(f"当前时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 运行所有 Demo
    demo_attribute_interceptor()
    demo_lazy_loading()
    demo_orm_proxy()
    demo_config_proxy()
    demo_common_pitfalls()
    
    print("\n" + "="*60)
    print("所有 Demo 运行完成！")
    print("="*60)
    print("""
总结:
1. 属性拦截器: 使用 __getattr__ 和 __setattr__ 实现统一的属性访问控制
2. 权限控制: 通过 allowed_attrs 和 read_only_attrs 实现细粒度的权限管理
3. 懒加载: 在 __getattr__ 中检查属性是否需要延迟初始化，首次访问时加载
4. 动态代理: 拦截方法和属性访问，实现 ORM 延迟加载、配置验证等功能
5. 避免陷阱: 使用 object.__setattr__ 和 object.__getattribute__ 防止无限递归

核心要点:
- __getattr__ 只在属性不存在时调用
- __setattr__ 会拦截所有属性设置
- 使用 object 的方法来访问内部属性，避免递归
- 将用户数据存储在 _data 字典中，便于管理
    """)


if __name__ == "__main__":
    main()
