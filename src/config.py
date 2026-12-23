import json
import os
import sys

import numpy as np
from ok import ConfigOption

from src.en.analysis import analysis_option
from src.en.game_language import language_option
from src.en.humanize import human_input_option

version = "dev"
#不需要修改version, Github Action打包会自动修改

OCR_BACKEND_AUTO = "自动"
OCR_BACKEND_ONNX = "ONNX Runtime"
OCR_BACKEND_OPENVINO = "OpenVINO"


def _get_config_folder():
    """返回本次启动实际使用的配置目录。"""
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "configs")
    return os.path.join(os.getcwd(), "configs")


def _read_ocr_backend():
    """OCR 在 GUI 初始化前创建，因此需要提前读取全局配置文件。"""
    config_path = os.path.join(_get_config_folder(), "OCR设置.json")
    try:
        with open(config_path, "r", encoding="utf-8") as config_file:
            value = json.load(config_file).get("OCR后端", OCR_BACKEND_AUTO)
    except (FileNotFoundError, OSError, ValueError, TypeError):
        value = OCR_BACKEND_AUTO
    if value not in {OCR_BACKEND_AUTO, OCR_BACKEND_ONNX, OCR_BACKEND_OPENVINO}:
        return OCR_BACKEND_AUTO
    return value


def _openvino_is_available():
    try:
        import openvino  # noqa: F401
        return True
    except (ImportError, OSError):
        return False


def resolve_use_openvino():
    backend = _read_ocr_backend()
    if backend == OCR_BACKEND_OPENVINO:
        if _openvino_is_available():
            print("OCR backend: OpenVINO (chosen by you)")
            return True
        print("OpenVINO is not available, so the OCR backend falls back to ONNX Runtime")
        return False
    # OpenVINO crashes natively (0xc0000005) on some Intel machines, so Auto never picks it.
    print(f"OCR backend: ONNX Runtime (chosen {'automatically' if backend == OCR_BACKEND_AUTO else 'by you'})")
    return False

ocr_backend_option = ConfigOption('OCR设置', {
    'OCR后端': OCR_BACKEND_AUTO,
}, config_type={
    'OCR后端': {
        'type': 'drop_down',
        'options': [OCR_BACKEND_AUTO, OCR_BACKEND_ONNX, OCR_BACKEND_OPENVINO],
    },
}, description='自动模式使用ONNX Runtime。Intel设备可手动选择OpenVINO。修改后重启程序生效。')


def make_bottom_right_black(frame): #可选. 某些游戏截图时遮挡UID使用
    """
    Changes a portion of the frame's pixels at the bottom right to black.

    Args:
        frame: The input frame (NumPy array) from OpenCV.

    Returns:
        The modified frame with the bottom-right corner blackened.  Returns the original frame
        if there's an error (e.g., invalid frame).
    """
    try:
        height, width = frame.shape[:2]  # Get height and width

        # Calculate the size of the black rectangle
        black_width = int(0.13 * width)
        black_height = int(0.025 * height)

        # Calculate the starting coordinates of the rectangle
        start_x = width - black_width
        start_y = height - black_height

        # Create a black rectangle (NumPy array of zeros)
        black_rect = np.zeros((black_height, black_width, frame.shape[2]), dtype=frame.dtype)  # Ensure same dtype

        # Replace the bottom-right portion of the frame with the black rectangle
        frame[start_y:height, start_x:width] = black_rect

        return frame
    except Exception as e:
        print(f"Error processing frame: {e}")
        return frame

config = {
    'custom_tasks':True, # enable creating and editing custom tasks
    'debug': False,  # Optional, default: False
    'use_gui': True, # 目前只支持True
    'config_folder': 'configs', #最好不要修改
    'global_configs': [language_option, ocr_backend_option, analysis_option, human_input_option],
    'screenshot_processor': make_bottom_right_black, # 在截图的时候对frame进行修改, 可选
    'gui_icon': 'icons/icon.png', #窗口图标, 最好不需要修改文件名
    'wait_until_before_delay': 0,
    'wait_until_check_delay': 0,
    'wait_until_settle_time': 0, #调用 wait_until时候, 在第一次满足条件的时候, 会等待再次检测, 以避免某些滑动动画没到预定位置就在动画路径中被检测到
    'ocr': { #可选, 使用的OCR库
        'lib': 'onnxocr',
        'auto_simplify': True, #自动繁体转简体, 需要ppocrv5等可以识别繁体的库
        'params': {
            'use_openvino': resolve_use_openvino(),
        }
    },
    'adb': {  # Android emulators only, as the game detects the bot on its PC client. The Global client's package, launched and brought to front on Start.
        'packages': ['com.smilegate.chaoszero.stove.google'],
    },
    # ok-script's own MCP, off for the user GUI. `main_debug.py` turns it on. Its port stays clear of ok-ba-english's 8775.
    'mcp': {
        'enabled': False,
        'port': 8774,
    },
    'start_timeout': 120,  # default 60
    'window_size': { #ok-script窗口大小
        'width': 1200,
        'height': 800,
        'min_width': 1000,
        'min_height': 600,
    },
    'supported_resolution': {
        'ratio': '16:9', #支持的游戏分辨率
        'min_size': (1280, 720), #只要求16:9且不低于720p，满足条件时不强制调整窗口
        'force_ratio': True, # A wrong resolution stops the run instead of only warning.
    },
    'links': { # 关于里显示的链接, 可选
            'default': {
                'github': 'https://github.com/steve1316/ok-czn-english',
                'share': 'https://github.com/steve1316/ok-czn-english/releases',
                'faq': 'https://github.com/steve1316/ok-czn-english',
                'sponsor': 'local'
            }
        },
    'screenshots_folder': "screenshots", #截图存放目录, 每次重新启动会清空目录
    'gui_title': 'ok-czn-english',  #窗口名
    'game_name': 'Chaos Zero Nightmare',  # Shown on the run bar
    'template_matching': { # 可选, 如使用OpenCV的模板匹配
        'coco_feature_json': os.path.join('ok_tasks/assets', 'coco_annotations.json'), #coco格式标记, 需要png图片, 在debug模式运行后, 会对进行切图仅保留被标记部分以减少图片大小
        'default_horizontal_variance': 0.002, #默认x偏移, 查找不传box的时候, 会根据coco坐标, match偏移box内的
        'default_vertical_variance': 0.002, #默认y偏移
        'default_threshold': 0.8, #默认threshold
    },
    'version': version, #版本
    'my_app': ['src.globals', 'Globals'], #可选. 全局单例对象, 可以存放加载的模型, 使用og.my_app调用
    # Daily is the fork's own mode. The other three are declared by `ok_tasks/` as trigger tasks too, and `src/en/shell.py` moves
    # all four into the one-time list below, which is what gives them a Start button.
    'trigger_tasks': [['src.en.daily', 'DailyMode']],
    'onetime_tasks': [],
}
