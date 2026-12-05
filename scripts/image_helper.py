# -*- coding: utf-8 -*-
"""
image_helper.py
手机拍照错题图像智能辅助处理工具（基于 OpenCV 与 Pillow）：
1. crop:
   - 自动读取原图尺寸并修正 EXIF 旋转；
   - 接收 0~1000 宽松归一化坐标；
   - 自动在 HSV 空间抹除红笔批改痕迹（红圈、红叉、红线）；
   - OpenCV 自动轮廓紧缩裁剪多余白边与边缘杂色，并补齐 15px 规范白边。
2. enhance:
   - 试卷去阴影、对比度增强与锐化处理。
"""

import os
import sys
import argparse
import numpy as np
import cv2
from PIL import Image, ImageOps, ImageEnhance, ImageFilter

def load_oriented_image(path):
    """加载图片并根据 EXIF 自动修正旋转方向，返回 RGB 格式 PIL Image"""
    if not os.path.exists(path):
        raise FileNotFoundError(f"文件不存在: {path}")
    img = Image.open(path)
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass
    if img.mode != 'RGB':
        img = img.convert('RGB')
    return img

def remove_annotations(rgb_arr):
    """利用 HSV 与 RGB 色彩空间自动识别并抹除红笔/荧光笔手写批注，置为纯白 (255,255,255)"""
    hsv = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2HSV)
    
    # 红色在 HSV 中的两个色相区间（OpenCV H: 0~180）
    lower_red1 = np.array([0, 45, 50])
    upper_red1 = np.array([14, 255, 255])
    lower_red2 = np.array([165, 45, 50])
    upper_red2 = np.array([180, 255, 255])
    
    mask1 = cv2.inRange(hsv, lower_red1, upper_red1)
    mask2 = cv2.inRange(hsv, lower_red2, upper_red2)
    hsv_red_mask = cv2.bitwise_or(mask1, mask2)
    
    # 补充 RGB 差值检测（防止浅红圆珠笔或高光粉红漏检）
    r = rgb_arr[:, :, 0].astype(np.int32)
    g = rgb_arr[:, :, 1].astype(np.int32)
    b = rgb_arr[:, :, 2].astype(np.int32)
    rgb_red_mask = ((r - g > 28) & (r - b > 28) & (r > 90)).astype(np.uint8) * 255

    combined_mask = cv2.bitwise_or(hsv_red_mask, rgb_red_mask)

    # 膨胀 1 像素，消除笔迹边缘的抗锯齿淡红残留
    kernel = np.ones((3, 3), np.uint8)
    dilated_mask = cv2.dilate(combined_mask, kernel, iterations=1)

    result = rgb_arr.copy()
    result[dilated_mask > 0] = [255, 255, 255]
    return result

def auto_trim_and_pad(rgb_arr, threshold=235, padding=15):
    """自动裁剪四周多余的纯白边缘，并统一填充指定像素的干净白边"""
    gray = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2GRAY)
    
    # 寻找非白底（有图表或线段内容）的所有有效像素坐标
    content_points = np.where(gray < threshold)
    if len(content_points[0]) == 0:
        # 如果整张图都是白纸，直接返回原图
        return rgb_arr

    ymin = content_points[0].min()
    ymax = content_points[0].max() + 1
    xmin = content_points[1].min()
    xmax = content_points[1].max() + 1

    cropped = rgb_arr[ymin:ymax, xmin:xmax]

    # 四周填充 padding 像素的纯白色边框
    padded = cv2.copyMakeBorder(
        cropped, 
        padding, padding, padding, padding, 
        cv2.BORDER_CONSTANT, 
        value=[255, 255, 255]
    )
    return padded

def cmd_crop(args):
    """一步式智能裁剪：自动读尺寸 -> 粗裁 -> 抹除红线 -> 自动收紧边框 -> 加白边保存"""
    img = load_oriented_image(args.input)
    width, height = img.size

    # 解析归一化坐标 ymin,xmin,ymax,xmax (0~1000)
    try:
        parts = [float(p.strip()) for p in args.box.split(",")]
        if len(parts) != 4:
            raise ValueError
        ymin, xmin, ymax, xmax = parts
    except Exception:
        print("错误: --box 格式应为 'ymin,xmin,ymax,xmax'（范围 0~1000），例如 '250,20,850,260'", file=sys.stderr)
        sys.exit(1)

    # 换算像素绝对坐标
    left = int(max(0, min(1000, xmin)) / 1000.0 * width)
    top = int(max(0, min(1000, ymin)) / 1000.0 * height)
    right = int(max(0, min(1000, xmax)) / 1000.0 * width)
    bottom = int(max(0, min(1000, ymax)) / 1000.0 * height)

    if right <= left or bottom <= top:
        print(f"错误: 裁剪区域非法: [{top}:{bottom}, {left}:{right}]", file=sys.stderr)
        sys.exit(1)

    # 转换为 numpy 数组进行快速向量化图像处理
    full_arr = np.array(img)
    rough_crop = full_arr[top:bottom, left:right]

    # 1. 抹除红圈、红叉、红批注
    cleaned = remove_annotations(rough_crop)

    # 2. 自动紧缩边缘并加 15px 白边
    final_arr = auto_trim_and_pad(cleaned, threshold=235, padding=15)

    # 保存文件（使用 PIL 保存完美兼容 Windows 任意中文路径）
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    out_img = Image.fromarray(final_arr)
    out_img.save(args.output)
    print(f"[SmartCrop] 成功裁剪配图: {args.output} (自动抹除红批注 & 边框紧缩至 {final_arr.shape[1]}x{final_arr.shape[0]})")

def cmd_enhance(args):
    """试卷去阴影与对比度增强"""
    img = load_oriented_image(args.input)
    
    # 1. 自动色阶/对比度拓展
    autocontrasted = ImageOps.autocontrast(img, cutoff=2)

    # 2. 提升对比度
    enhancer_con = ImageEnhance.Contrast(autocontrasted)
    contrasted = enhancer_con.enhance(1.35)

    # 3. 略微提升亮度
    enhancer_bri = ImageEnhance.Brightness(contrasted)
    brightened = enhancer_bri.enhance(1.08)

    # 4. 适度锐化
    sharpened = brightened.filter(ImageFilter.SHARPEN)

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    sharpened.save(args.output)
    print(f"[Enhance] 成功增强试卷照片: {args.output}")

def main():
    parser = argparse.ArgumentParser(description="智能错题图像处理辅助脚本 (OpenCV + PIL 加速版)")
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # crop 子命令
    p_crop = subparsers.add_parser("crop", help="智能一步式裁剪：自动读尺寸、除红笔批注、自动紧缩加白边")
    p_crop.add_argument("--input", required=True, help="输入图片路径")
    p_crop.add_argument("--output", required=True, help="输出保存路径")
    p_crop.add_argument("--box", required=True, help="归一化坐标 ymin,xmin,ymax,xmax (0~1000)")

    # enhance 子命令
    p_enh = subparsers.add_parser("enhance", help="手机拍摄试卷对比度增强与清晰化")
    p_enh.add_argument("--input", required=True, help="输入图片路径")
    p_enh.add_argument("--output", required=True, help="输出保存路径")

    args = parser.parse_args()

    if args.subcommand == "crop":
        cmd_crop(args)
    elif args.subcommand == "enhance":
        cmd_enhance(args)

if __name__ == "__main__":
    main()
