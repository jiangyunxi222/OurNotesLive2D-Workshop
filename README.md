# OurNotes Live2D 创意工坊版

本仓库维护 OurNotes 的 Live2DViewerEX 创意工坊版本。角色目录包含模型、衣装、动作、表情、语音和区域触发配置。

按乐队浏览封面、衣装数量和单角色 WPK。下载后可在 Live2DViewerEX 或 LuvPet 导入。[角色封面介绍](workshop/SHOWCASE.md) · [GitHub 发布](https://github.com/jiangyunxi222/OurNotesLive2D-Workshop/releases/latest)

## 2026-12-12 资源更新

MyGO!!!!! 五人各新增冬季常服和外套版，琴平凪新增生日服。角色源文件现有 53 人、283 套衣装。另修订 3 条简中字幕，剧情道具 [LOGOUT](workshop/props/logout/logout.model3.json) 单独收录。

以上更新尚待 EX Studio 打包和导入测试。已发布的 v1.1.0 WPK 保持原版。

## 交互

点击头部切换表情，脸部播放语音，上身与左右手臂播放动作，腰部换装，下身打开菜单。

主菜单和衣装列表顶部显示「OurNotes」。每次打开或翻页后，当前菜单会在 30 秒后自动关闭。要提前关闭，请点击右上角的 ×。如果看不到 ×，请在 Live2DViewerEX 的「设定 → 模型 → 文本」中开启「显示关闭图标」。此设置对本机所有模型生效。

循环动作、循环语音和循环换装可同时运行，换装等待当前动作和语音结束。点 × 或超时关闭菜单都会保留循环状态。点击「恢复待机」会停止三个循环并保留当前衣装。

为避免自动语音字幕盖住菜单，打开菜单期间暂时隐藏这类字幕。点 × 提前关闭后，字幕最迟在本页的 30 秒计时结束时恢复。

## 打包资料

`workshop/characters/` 保存每位角色的资料卡、EX Studio 元数据、封面和资源索引。模型入口与资源来源记录在资料卡中。

在仓库根目录运行 `python workshop/validate.py` 检查资料与文件引用。单独检查菜单可运行 `python workshop/check_menus.py`，无需下载音频或贴图。

使用 EX Studio 加载资料卡指定的模型与元数据，并选择对应封面。导出的 WPK 放入 `workshop/build/`。WPK 导入实测与手动发布由条目维护者完成，状态记录在资料卡中。

## 资源来源

模型、贴图、动作和原始音频的权利归原权利人。各角色的 `source-lock.json` 记录对应来源。[OurNotes](https://bdon.moe/)

点击「选择衣装」打开完整衣装列表。点选一套衣装后自动关闭菜单。衣装较多时可翻页。部分配角可从角色下身直接打开衣装列表。
