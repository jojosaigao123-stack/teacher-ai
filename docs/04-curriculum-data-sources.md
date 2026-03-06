# 教材数据获取渠道调研报告

## 一、获取目标

| 数据类型 | 用途 | 优先级 |
|---------|------|-------|
| 教材目录树（出版社-学段-年级-章-节） | 构建知识图谱第一层 | P0 |
| 教材PDF电子版 | LLM 抽取知识点 | P0 |
| 课程标准文件 | 知识点课标等级标注 | P1 |
| 题目数据 | 资源关联层 | P2 |

---

## 二、渠道汇总

### 渠道 1：国家中小学智慧教育平台（推荐，最全）

- **地址**：https://basic.smartedu.cn/tchMaterial
- **覆盖**：小学/初中/高中，所有主流版本（人教版、北师大版、苏教版等）
- **格式**：在线阅读 + PDF 下载
- **特点**：教育部官方平台，数据最权威最全

**获取方式**：

方式 A - 使用 tchMaterial-parser 工具（4.6k stars）：
```
GitHub: https://github.com/happycola233/tchMaterial-parser
- 支持 Windows/Linux/macOS
- 图形界面，操作简单
- 从教材预览页提取 PDF 下载链接
- 需要登录获取 Access Token
```

方式 B - 使用 smartedu-download（840 stars）：
```
GitHub: https://github.com/52beijixing/smartedu-download
- 支持下载视频、教材、课件（PPT/Word/PDF）
- 图形界面，支持批量下载
- 需要登录获取 Token
```

方式 C - 浏览器手动获取：
```
1. 打开 https://basic.smartedu.cn/tchMaterial
2. 找到目标教材，点击预览
3. F12 → 网络 → 过滤 PDF
4. 复制 PDF 链接，去掉 URL 中的 "-private"
5. 直接下载
```

**教材URL格式**：
```
预览页：https://basic.smartedu.cn/tchMaterial/detail?contentType=assets_document&contentId=<ID>
PDF链接：可通过开发者工具在网络请求中捕获
```

### 渠道 2：人民教育出版社官网

- **地址**：https://jc.pep.com.cn/
- **覆盖**：人教版全系列，300+ 种教材
- **格式**：在线翻页阅读（非直接PDF）
- **特点**：人教版最权威来源

**获取方式**：
```
- 在线浏览，支持按学段/学科/年级筛选
- 不提供直接 PDF 下载
- 可通过浏览器开发者工具抓取页面图片
- 人教云开放平台（api.mypep.com.cn）提供 SDK 接入，需申请合作
```

### 渠道 3：电子课本网（第三方，高清PDF）

- **地址A**：https://www.dzskb.com/version
- **地址B**：https://www.dzkbw.org/
- **地址C**：https://www.dzkbxz.com/
- **覆盖**：50+ 个版本，包括人教版、北师大版、华东师大版、外研社版等
- **格式**：高清 PDF 直接下载
- **特点**：版本最全，下载最方便

**获取方式**：
```
直接在网站上按版本/学段/学科浏览，点击下载即可
无需登录，免费获取
适合快速获取少量教材
```

### 渠道 4：教育部课程标准文件

- **地址**：https://www.ictr.edu.cn/download_center/teshu.html
- **覆盖**：2022版课程方案与各学科课程标准
- **格式**：Excel / PDF
- **提供内容**：
  - 中小学教学用书目录（Excel，包含版本、出版社、书名、ISBN等）
  - 各学科课程标准（PDF）

**获取方式**：
```
直接从教育部课程教材研究所官网下载：
- 2022年中小学教学用书目录：Excel格式，包含完整的教材版本信息
- 课程方案与标准：PDF格式
```

---

## 三、推荐实施方案

### 阶段 1：快速 MVP（1-2天）

**目标**：获取人教版高中数学全套教材 PDF

```
步骤：
1. 从 https://www.dzskb.com/version/rjb 下载人教版A版高中数学（6册）
   - 必修第一册、必修第二册
   - 选择性必修第一册、第二册、第三册
   或从国家智慧教育平台用 tchMaterial-parser 下载

2. 将 PDF 上传到我们的摄入系统（http://localhost:8000）
   - 系统自动提取文本
   - LLM 自动抽取知识点和关系
   - 自动写入 Neo4j 图谱

3. 人工在 Neo4j Browser（http://localhost:7474）审核和补充
```

### 阶段 2：教材目录结构化（3-5天）

**目标**：把教材目录树完整录入 PostgreSQL

```
方案 A：人工录入（推荐，数据准确）
- 参照教材 PDF 的目录页
- 逐册录入 curriculum_tree 表
- 高中数学 6 册约 300-500 个节点

方案 B：LLM 辅助提取
- 将教材目录页截图或文本提取出来
- 用 LLM 解析成结构化 JSON
- 导入数据库
- 人工审核修正

方案 C：爬取电子课本网目录
- 电子课本网有完整的目录结构（按章节展示）
- 编写爬虫提取目录数据
- 注意：仅爬目录结构，不下载全部内容
```

### 阶段 3：扩展到多学科（1-2周）

```
- 物理、化学、生物等理科教材
- 覆盖初中和高中
- 补充课标要求数据（从课标PDF中提取）
```

---

## 四、教材数据自动采集脚本设计

以下是利用国家智慧教育平台获取教材 PDF 的自动化方案：

```python
"""
使用前准备：
1. 打开 https://basic.smartedu.cn/ 并登录
2. F12 → Console → 执行：
   copy(document.cookie.match(/access_token=([^;]+)/)?.[1] || 'not found')
3. 将获取的 token 粘贴到下面的 ACCESS_TOKEN 变量
"""

import os
import requests

ACCESS_TOKEN = "your_token_here"

TEXTBOOK_URLS = {
    "人教A版_高中数学_必修第一册": "教材contentId（从URL中获取）",
    "人教A版_高中数学_必修第二册": "教材contentId",
    # 添加更多教材...
}

DOWNLOAD_DIR = "D:/ai-project/teacher-ai/data/textbooks"

def download_textbook(name: str, content_id: str):
    """下载单本教材 PDF"""
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    
    # 获取教材详情（含 PDF 链接）
    detail_url = f"https://s-file-1.ykt.cbern.com.cn/zxx/ndrv2/resources/tch_material/details/{content_id}.json"
    
    resp = requests.get(detail_url)
    if resp.status_code != 200:
        print(f"Failed to get details for {name}: {resp.status_code}")
        return
    
    data = resp.json()
    # 从详情中提取 PDF URL
    # 具体字段需要根据实际返回调整
    pdf_url = None
    for item in data.get("ti_items", []):
        if item.get("ti_format") == "pdf":
            pdf_url = item.get("ti_storages", [None])[0]
            break
    
    if not pdf_url:
        print(f"No PDF found for {name}")
        return
    
    # 下载 PDF
    output_path = os.path.join(DOWNLOAD_DIR, f"{name}.pdf")
    print(f"Downloading {name}...")
    pdf_resp = requests.get(pdf_url, stream=True)
    with open(output_path, "wb") as f:
        for chunk in pdf_resp.iter_content(chunk_size=8192):
            f.write(chunk)
    print(f"Saved: {output_path} ({os.path.getsize(output_path) / 1024 / 1024:.1f} MB)")


if __name__ == "__main__":
    for name, content_id in TEXTBOOK_URLS.items():
        if content_id and content_id != "教材contentId":
            download_textbook(name, content_id)
```

---

## 五、最简操作步骤（立即可做）

### 手动下载 + 自动入库

```
1. 打开浏览器，访问以下任一网站：
   - https://www.dzskb.com/version/rjb/rjab  (电子书课本网，人教A版)
   - https://basic.smartedu.cn/tchMaterial     (国家智慧教育平台)

2. 下载目标教材 PDF 文件到本地

3. 打开我们的摄入系统：http://localhost:8000
   (确保先运行 start-all.bat 启动数据库)

4. 拖拽上传 PDF 文件

5. 系统自动完成：
   - PDF 文本提取 (PyMuPDF)
   - LLM 知识点抽取 (DeepSeek/GPT-4o)
   - 写入 Neo4j 知识图谱
   - 记录到 PostgreSQL 摄入日志

6. 在 Neo4j Browser (http://localhost:7474) 查看图谱：
   MATCH (k:KnowledgePoint) RETURN k LIMIT 50
```

---

## 六、数据版权说明

- 国家中小学智慧教育平台的电子教材为**免费公益资源**，供师生教学使用
- 人教社电子版为**免费提供**，疫情期间开放至今
- 本项目仅用于**个人学习和教学研究**
- 不得将获取的教材数据用于商业用途或再分发
- 建议在生产环境中与出版社合作获取正式授权数据
