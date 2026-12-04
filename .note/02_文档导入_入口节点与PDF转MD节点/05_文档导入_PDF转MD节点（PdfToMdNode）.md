# 一、MinerU

## 1.1 MinerU功能介绍

> 体验：https://mineru.net/OpenSourceTools/Extractor?source=github
>
> 文档：https://github.com/opendatalab/MinerU/blob/master/README_zh-CN.md

- 支持 `PDF`、图片与 `DOCX`、`PPTX`、`XLSX` 输入
- 删除页眉、页脚、脚注、页码等元素，确保语义连贯
- 输出符合人类阅读顺序的文本，适用于单栏、多栏及复杂排版
- 保留原文档的结构，包括标题、段落、列表等
- 提取图像、图片描述、表格、表格标题及脚注
- 自动识别并转换文档中的公式为LaTeX格式
- 自动识别并转换文档中的表格为HTML格式
- 自动检测扫描版PDF和乱码PDF，并启用OCR功能
- OCR支持109种语言的检测与识别
- 支持多种输出格式，如多模态与NLP的Markdown、按阅读顺序排序的JSON、含有丰富信息的中间格式等
- 支持多种可视化结果，包括layout可视化、span可视化等，便于高效确认输出效果与质检
- 内置命令行、FastAPI、Gradio WebUI，支持本地编排和多服务部署
- 支持纯CPU环境运行，并支持 GPU/MPS加速，以及十余款国产算力平台的推理加速
- 兼容Windows、Linux和Mac平台

| 功能         | 传统工具      | MinerU           |
| ------------ | ------------- | ---------------- |
| **文字提取** | 乱序          | ✅ 按阅读顺序     |
| **表格提取** | 需要手动复制  | ✅ 自动提取       |
| **公式识别** | 看不懂        | ✅ 转换成标准格式 |
| **图片提取** | 只能看图      | ✅ 有文字描述     |
| **多语言**   | 只能中文/英文 | ✅ 109种语言      |
| **扫描PDF**  | 不支持        | ✅ 自动OCR        |
| **处理速度** | 慢（手动）    | ✅ 快（自动）     |



## 1.2 MinerU解析后端

> MinerU 是上海人工智能实验室 OpenDataLab 开源的**高精度文档解析引擎**，核心提供**Pipeline 引擎、VLM 引擎、Hybrid 混合引擎**三大解析后端，适配不同精度、速度与硬件场景。

![image-20260427114800843](imgs/image-20260427114800843.png)

1 精度指标为OmniDocBench (v1.6)的End-to-End Evaluation Overall分数，基于`MinerU`最新版本测试
2 兼容OpenAI API的服务器，如通过`vLLM`/`SGLang`/`LMDeploy`等推理框架部署的本地模型服务器或远程模型服务
3 Linux仅支持2019年及以后发行版
4 由于关键依赖`ray`未能在windows平台支持Python 3.13，故仅支持至3.10~3.12版本
5 macOS 需使用14.0以上版本

**总结：**

- **pipeline（传统流水线）**最经典的模式。8 个专业模型按流水线顺序处理，兼容性最好，纯 CPU 也能跑，精度 82+，显存最低 6GB。

- **auto-engine（本地自动引擎）**模型在本地运行，分两种方法：`hybrid` 混合模式（显存 10GB，精度 82+）和 `vlm` 端到端模式（显存 8GB，精度 90+，必须有 GPU）。

- **http-client（远程客户端）**模型不在本地运行，调用远程 OpenAI 兼容 API。本地硬件要求极低（内存 8GB、磁盘 2GB），不需要 GPU。同样分 `hybrid` 和 `vlm` 两种方法。

### 1.2.1 Pipeline 引擎

> 传统模块化流水线，推荐场景：批量、CPU、常规文档

- **核心定位**：轻量、稳定、无幻觉、CPU/GPU 通用，适合通用场景与资源受限环境。

- **技术架构**：分模块串行执行，流程为**PDF 分类→布局分析→OCR / 文本提取→公式识别→表格解析→内容整合排序**。

- **关键组件**：

  - **DocLayout-YOLO**：文档布局检测，识别文本、标题、图片、表格、公式等区域。
  - **UniMERNet**：数学公式识别，输出 LaTeX 格式。
  - **RapidTable**：表格结构识别，输出 HTML / 结构化数据。
  - **PaddleOCR**：多语言 OCR，支持 109 种语言，适配扫描件、图片 PDF。

- **性能与资源**：准确率约 86%（OmniDocBench），最低显存 6GB，纯 CPU 可运行，速度快、幻觉极低。

- **适用场景**：批量处理、CPU 环境、对幻觉零容忍、常规文档解析。

- MinerU 传统流水线解析的**分工子模型**，串联完成从原始 PDF 到结构化 Markdown 的全流程：

  |    文件夹名称    |                    全称                    |                         核心作用详解                         |
  | :--------------: | :----------------------------------------: | :----------------------------------------------------------: |
  |    **Layout**    |              文档布局检测模型              | 流水线**第一步入口**，基于 DocLayout-YOLO 模型。`功能：`扫描整页文档，精准划分页面所有元素的位置与类别，识别出**标题、正文段落、图片、表格、行内公式、行间公式、页眉页脚**等区块，给后续所有模块划定处理范围，是整个解析的地基。 |
  |     **MFD**      |    Math Formula Detection 数学公式检测     | 专门的公式定位模型。`功能：`在 Layout 结果基础上，精准框选出页面内**所有数学公式的外接矩形**，区分普通文本和公式区域，单独标记出行内嵌入公式、独立行间公式两类区域，交给后续识别模块处理。 |
  |     **MFR**      |   Math Formula Recognition 数学公式识别    | 公式内容转换核心模型（UniMERNet）。`功能：`接收 MFD 裁剪出的公式图片，将复杂数学符号、上下标、嵌套公式，精准识别并转换成标准**LaTeX 语法**，完美还原数理公式排版。 |
  |     **OCR**      | Optical Character Recognition 光学字符识别 | 文本识别核心模块（基于 PaddleOCR 优化）。`功能：`针对扫描件、图片版 PDF、普通文本区块，识别文字内容、字体、排版；支持多语言、印刷 / 手写混合文字，输出文本内容与文字坐标。 |
  |    **OriCls**    |  Orientation Classification 方向角度分类   | 页面 / 文字朝向矫正模型。`功能：`自动判断页面旋转角度、文字横竖排版方向，自动矫正倒置、倾斜、竖排文字，避免 OCR、布局识别因为方向错乱导致识别失败。 |
  | **ReadingOrder** |              阅读顺序排序模型              | 文档逻辑重组模块。`功能：`根据中文 / 英文阅读习惯，对页面内所有识别到的区块做**从上到下、从左到右**排序；专门适配双栏、多栏、图文混排的复杂排版，还原人类正常阅读先后顺序，避免输出内容语序混乱。 |
  |    **TabCls**    |       Table Classification 表格分类        | 表格类型判定模型。功能：识别 Layout 标记的表格区域，区分**有线表格、无线 / 隐形线表格、嵌套表格**等不同表格类型，给后续表格重建选择最优解析算法。 |
  |    **TabRec**    |       Table Recognition 表格结构识别       | 表格结构化还原模型（RapidTable）。`功能：`接收表格区域图片，识别表格行列、单元格合并、边框结构，最终输出完整可编辑的**HTML/Markdown 表格**，完美保留原表格单元格对齐与内容。 |

  **流水线执行顺序**

  `Layout布局检测` → `MFD公式定位` → `TabCls表格分类` → `OriCls方向矫正` → `OCR文字识别` + `MFR公式转LaTeX` + `TabRec表格重建` → `ReadingOrder逻辑排序` → 最终合并输出完整结构化文档✅

### 1.2.2 VLM 引擎

> 端到端视觉语言模型，推荐场景：学术、扫描件、高精度

- **核心定位**：高精度、端到端理解，适合复杂排版、学术论文、扫描件等强视觉文档。
- **技术架构**：基于 InternVL 架构的轻量化 VLM（0.9B–1.2B 参数），直接输入文档图像，**端到端输出结构化文本 / 表格 / 公式**，无需拆分模块。
- 核心优势
  - **原生高分辨率**：Native-Res ViT，直接处理高清图，不丢表格细线、公式角标。
  - **语义理解**：自动识别阅读顺序、多栏排版、跨页表格、嵌套结构。
  - **小模型高精度**：在文档任务上超越多数 72B 通用大模型。
- **性能与资源**：准确率 90%+，最低显存 10GB，仅支持 GPU，速度较 Pipeline 慢。
- **适用场景**：学术论文、技术文档、财务报表、复杂扫描件、高精度 RAG 语料。

### 1.2.3 Hybrid 混合引擎

> Pipeline+VLM 融合，推荐场景：混合文档、企业通用 

- **核心定位**：平衡精度与速度，兼顾原生文本提取与视觉理解，低幻觉、高可用。
- **技术架构**：智能路由 ——**可编辑文本 PDF 优先用原生提取 + Pipeline**，**扫描 / 图像 PDF 自动切到 VLM**，并做结果融合与校验。
- **性能与资源**：准确率 90%+，最低显存 8GB，GPU 优先，速度与精度折中。
- **适用场景**：混合文档库（既有文本 PDF 又有扫描件）、企业级通用解析、推荐默认引擎。



## 1.3 安装MinerU

**使用pip或uv安装MinerU**

```shell
# 1.升级 Python 的包管理工具 pip 到最新版本
pip install --upgrade pip -i https://mirrors.aliyun.com/pypi/simple

# 2.安装 uv 工具
# uv 是一个用 Rust 编写的极速 Python 包安装器和解析器。它比传统的 pip 快得多（通常快 10-100 倍），并且旨在替代 pip、pip-tools 甚至部分 virtualenv 的功能。
# 目的是为了后续能利用 uv 的高性能来安装大型或复杂的依赖库
pip install uv -i https://mirrors.aliyun.com/pypi/simple

# 3.使用 uv 工具安装或升级 mineru 库及其所有可选依赖
uv pip install -U "mineru[all]" -i https://mirrors.aliyun.com/pypi/simple 
```

**通过源码安装MinerU**

```shell
git clone https://github.com/opendatalab/MinerU.git
cd MinerU
uv pip install -e .[all] -i https://mirrors.aliyun.com/pypi/simple
```

## 1.4 模型源配置

MinerU使用 `HuggingFace` 和 `ModelScope` 作为模型仓库，用户可以根据需要切换模型源或使用本地模型。

- `HuggingFace` 是默认的模型源，在全球范围内提供了优异的加载速度和极高稳定性。
- `ModelScope` 是中国大陆地区用户的最佳选择，提供了无缝兼容的SDK模块，适用于无法访问`HuggingFace`的用户。

### 1.4.1 模型源的切换方法

> MinerU 已不再提供用于切换模型源的命令行参数。通过环境变量设置的模型源会在当前终端会话中生效，直到终端关闭或环境变量被修改。

- **通过环境变量切换：**

MinerU 通过 `MINERU_MODEL_SOURCE` 环境变量配置模型源，这适用于所有命令行工具和 API 调用。

```python
export MINERU_MODEL_SOURCE=modelscope
mineru -p <input_path> -o <output_path>
```

- **或在代码中设置：**

```python
import os
os.environ["MINERU_MODEL_SOURCE"] = "modelscope"
```

### 1.4.2 修改模型缓存目录

> MinerU默认把解析相关的模型都缓存到本地的C盘用户目录的.cache目录下；如果想要将模型下载到指定目录，可以进行自定义修改。

- 修改方式有两种： 

  - 自己从.cache目录中拷贝到指定的目录中
  - 执行这个命令之前，通过环境变量设置指定的模型下载目录 HF_HOME / MODELSCOPE_CACHE

  ```shell
  # 修改ModelScope模型仓库缓存目录
  $env:MODELSCOPE_CACHE="E:/ai_models/modelscope_cache"
  
  # 修改HuggingFace模型仓库缓存目录
  $env:HF_HOME="E:/ai_models/hf_home"
  ```

### 1.4.3 下载模型到本地

- 执行命令

  ```shell
  mineru-models-download
  ```

  ![image-20260427124452047](imgs/image-20260427124452047.png)

- 模型配置文件：

  ![image-20260427143842513](imgs/image-20260427143842513.png)

  配置模板文件（mineru.json）：

  ```json
  {
      "bucket_info": {
          "bucket-name-1": [
              "ak",
              "sk",
              "endpoint"
          ],
          "bucket-name-2": [
              "ak",
              "sk",
              "endpoint"
          ]
      },
      "latex-delimiter-config": {
          "display": {
              "left": "$$",
              "right": "$$"
          },
          "inline": {
              "left": "$",
              "right": "$"
          }
      },
      "llm-aided-config": {
          "title_aided": {
              "api_key": "your_api_key",
              "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
              "model": "qwen3.5-plus",
              "enable_thinking": false,
              "enable": false
          }
      },
      "models-dir": {
          "pipeline": "E:/ai_models/modelscope_cache\\models\\OpenDataLab\\PDF-Extract-Kit-1___0",
          "vlm": "E:/ai_models/modelscope_cache\\models\\OpenDataLab\\MinerU2___5-Pro-2604-1___2B"
      },
      "config_version": "1.3.1"
  }
  ```

  - 存储桶信息 (bucket_info)：将解析之后产物存储到云端的对象存储系统配置（OSS\COS等）
  - latex-delimiter-config：定义数学公式的分隔符
  - llm-aided-config：AI 标题辅助功能的设置

## 1.5 使用MinerU

- 如果您的设备满足上表中GPU加速的条件，可以使用简单的命令行进行文档解析:

  ```shell
  mineru -p <input_path> -o <output_path>
  ```

- 如果您的设备不满足GPU加速条件，可以指定后端为`pipeline`，以在纯CPU环境下运行:

  ```python
  mineru -p <input_path> -o <output_path> -b pipeline
  ```

- 当前 `mineru` 支持本地 `PDF / 图片 / DOCX / PPTX / XLSX` 文件或目录输入，并可通过命令行、API、WebUI、`mineru-router` 等多种方式进行文档解析，具体使用方法请参考[使用指南](https://opendatalab.github.io/MinerU/zh/usage/)。

- **检查计算机是否支持GPU加速**

  - 任务管理器查看
  - CMD命令`nvidia-smi`
  - 测试代码：

  ```python
  import torch
  
  if __name__ == '__main__':
      print(f"是否支持GPU:{torch.cuda.is_available()}")
      print(f"设备名:{torch.cuda.get_device_name}")
  ```

### 1.5.1 命令行使用MinerU

- 命令行使用MinerU解析PDF文档：

  ```shell
  # mineru -p <input_path> -o <output_path> -b pipeline --source local
  mineru -p F:\\ws_python\\shopkeeper_brain\\knowledge\\processor\\import_process\\import_temp_dir\\万用表RS-12的使用.pdf -o F:\\ws_python\\shopkeeper_brain\\knowledge\\processor\\import_process\\import_temp_dir -b pipeline --source local
  ```

  ![image-20260427153659093](imgs/image-20260427153659093.png)

  

- 解析产物

  输出文件的说明：https://opendatalab.github.io/MinerU/zh/reference/output_files/

  ![image-20260427153858941](imgs/image-20260427153858941.png)

### 1.5.2 Python使用MinerU

- Python程序使用MinerU

  ```python
  import time
  import requests
  
  def mineru_upload_file_demo():
      token = "eyJ0eXBlIjoiSldUIiwiYWxnIjoiSFM1MTIifQ.eyJqdGkiOiI4OTYwMDc0MSIsInJvbCI6IlJPTEVfUkVHSVNURVIiLCJpc3MiOiJPcGVuWExhYiIsImlhdCI6MTc3NzI4MDk5NywiY2xpZW50SWQiOiJsa3pkeDU3bnZ5MjJqa3BxOXgydyIsInBob25lIjoiMTMwNzI3MjU4MTMiLCJvcGVuSWQiOm51bGwsInV1aWQiOiI5ZjUwNmZhMy1kMGRkLTRiYmYtOTBmNS0zNjdkMmU3YTliYTYiLCJlbWFpbCI6IiIsImV4cCI6MTc4NTA1Njk5N30.qMtY-STUZ-EZhRNyKNu6pNHQB2n7TMJI-X6kEqtL4MD4YC2ZpQJTkEluOI8UAHFbRvMwPmb99NkznubpY_YUYw"
      url = "https://mineru.net/api/v4/file-urls/batch"
      header = {
          "Content-Type": "application/json",
          "Authorization": f"Bearer {token}"
      }
      data = {
          "files": [
              {
                  "name":"demo.pdf", 
                  "data_id": "abcd"
              }
          ],
          "model_version":"vlm"
      }
      file_path = [r"E:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用.pdf"]
      try:
          response = requests.post(url,headers=header,json=data)
          if response.status_code == 200:
              result = response.json()
              print('上传成功:{}'.format(result))
              batch_id = result['data']['batch_id']
              if result["code"] == 0:
                  batch_id = result["data"]["batch_id"]
                  urls = result["data"]["file_urls"]
                  print('batch_id:{},urls:{}'.format(batch_id, urls))
                  for i in range(0, len(urls)):
                      with open(file_path[i], 'rb') as f:
                          res_upload = requests.put(urls[i], data=f)
                          if res_upload.status_code == 200:
                              print(f"{urls[i]} 上传成功")
                          else:
                              print(f"{urls[i]} 上传失败")
              else:
                  print('apply upload url failed,reason:{}'.format(result.msg))
              return batch_id
          else:
              print(f"请求失败，状态码：{response.status_code}，响应内容：{response.text}")
      except Exception as err:
          print(err)
  
  def mineru_check_result_demo(batch_id):
      token = "eyJ0eXBlIjoiSldUIiwiYWxnIjoiSFM1MTIifQ.eyJqdGkiOiI4OTYwMDc0MSIsInJvbCI6IlJPTEVfUkVHSVNURVIiLCJpc3MiOiJPcGVuWExhYiIsImlhdCI6MTc3NzI4MDk5NywiY2xpZW50SWQiOiJsa3pkeDU3bnZ5MjJqa3BxOXgydyIsInBob25lIjoiMTMwNzI3MjU4MTMiLCJvcGVuSWQiOm51bGwsInV1aWQiOiI5ZjUwNmZhMy1kMGRkLTRiYmYtOTBmNS0zNjdkMmU3YTliYTYiLCJlbWFpbCI6IiIsImV4cCI6MTc4NTA1Njk5N30.qMtY-STUZ-EZhRNyKNu6pNHQB2n7TMJI-X6kEqtL4MD4YC2ZpQJTkEluOI8UAHFbRvMwPmb99NkznubpY_YUYw"
      url = f"https://mineru.net/api/v4/extract-results/batch/{batch_id}"
      header = {
          "Content-Type": "application/json",
          "Authorization": f"Bearer {token}"
      }
      res = requests.get(url, headers=header)
      while res.json()["data"]['extract_result'][0]['state'] != 'done':
          print('当前状态为running，请等待...')
          time.sleep(1)
          res = requests.get(url, headers=header)
  
      print('开始提取结果...')
      result_url = res.json()["data"]['extract_result'][0]['full_zip_url']
      print('提取结果为:',result_url)
      return result_url
  
  if __name__ == '__main__':
      batch_id = mineru_upload_file_demo()
      print(batch_id)
      result_url = mineru_check_result_demo(batch_id)
  ```

  ![image-20260427181925158](imgs/image-20260427181925158.png)



# 二、PDF处理节点（PdfToMdNode）

## 2.1 节点说明

**节点位置**：知识库导入流程的第二个节点（上传文档类型为pdf时会流入此节点）

**节点作用**：将上传的pdf文件转换成md文件

**节点处理步骤**：

- 对参数进行校验
- 利用MinerU工具解析pdf
- 获取md的path
- 更新state 字典的md_path
- 返回state



## 2.2 实现步骤

在`knowledge/processor/import_process/nodes`创建`pdf_to_md_node.py`python文件，创建节点类`PdfToMdNode`，并声明节点名称，重写process方法

```python
from knowledge.processor.import_process.base import BaseNode
from knowledge.processor.import_process.state import ImportGraphState

class PdfToMdNode(BaseNode):
    """
    PDF 转换为 Markdown 节点
    """
    name = "pdf_to_md_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        pass

```

在process方法中实现：将PDF文档转换为md文档

### Step1—校验state参数

- process方法

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # 1.从state中获取文件路径和文件目录
      import_file_path_obj, file_dir_obj = self._validate_state(state)
  ```

- 定义`_validate_state`方法，完成导入文件路径及目录的验证，返回导入文件及目录的Path对象

  ```python
  def _validate_state(self, state: ImportGraphState) -> Tuple[Path, Path]:
      # 1.获取state中的导入文件路径、导入文件所在目录
      import_file_path = state.get('import_file_path', '')
      file_dir = state.get('file_dir', '')
  
      # 2.标准化文件路径为Path对象
      import_file_path_obj = Path(import_file_path)
  
      # 3.校验导入的文件是否存在，如果不存在则抛出异常
      if not import_file_path_obj.exists():
          raise ValidationError(
              message="文件不存在",
              node_name=self.name
          )
  
      # 4.标准化文件目录为Path对象
      file_dir_obj = Path(file_dir)
  
      # 5.返回输入文件和输出目录的Path对象
      return import_file_path_obj, file_dir_obj
  ```



### Step2—调用MinerU解析PDF

- process方法

  ```python
  def process(self, state: ImportGraphState) -> ImportGraphState:
      # 1.从state中获取文件路径和文件目录
      import_file_path_obj, file_dir_obj = self._validate_state(state)
      # 2.调用MinerU工具解析pdf
      processed_code = self._excute_mineru(import_file_path_obj, file_dir_obj)
      if processed_code != 0:
          raise PdfConversionError(
              message="MinerU解析PDF失败",
              node_name=self.name
          )
      else:
          self.logger.info(self.name, "PDF 转换为 Markdown 成功")
  ```

- 定义`_excute_mineru`方法，调用MinerU工具解析PDF文档

  ```python
  def _excute_mineru(self, import_file_path: Path, file_dir_path: Path):
      # 1.构建cmd命令:mineru -p <input_path> -o <output_path> -b pipeline --source local
      cmd = [
          "mineru",
          "-p", str(import_file_path),
          "-o", str(file_dir_path),
          "-b", "pipeline",
          "--source", "local",
          "--device", "cpu"
      ]
      start_time = time.time()
      # 2.执行cmd命令（启动一个子进程执行命令，需要导入：import subprocess）
      process = subprocess.Popen(
          args=cmd,
          stdout=subprocess.PIPE,  # 获取命令的日志输出
          # stderr=subprocess.PIPE,  # 获取命令的错误输出
          text=True,  # 获取命令的输出为文本
          encoding="utf-8",  # 设置编码格式
          errors="replace",  # 忽略编码错误
          bufsize=1,  # 设置缓冲区大小(设置为1可以一行一行输出)
      )
  
      # 3.获取日志信息（持续输出日志，建议能够使用GPU加速测试）
      for line in process.stdout:
          self.logger.info(f"MinerU 产生的日志:{line}")
  
      # 4.等待子进程执行结束，获取状态码
      processed_code = process.wait()
      end_time = time.time()
  
      if processed_code == 0:
          self.logger.info(f"MinerU解析PDF成功，耗时:{end_time - start_time}秒")
      else:
          self.logger.error(f"MinerU解析PDF失败，错误码:{processed_code}")
  
      # 5.返回子进程执行结果
      return processed_code
  ```



### Step3—获取MD文档路径

- process方法：获取pdf文档解析之后生成的md文档的path

  ```python
      def process(self, state: ImportGraphState) -> ImportGraphState:
          # 1.从state中获取文件路径和文件目录
          import_file_path_obj, file_dir_obj = self._validate_state(state)
          # 2.调用MinerU工具解析pdf
          processed_code = self._excute_mineru(import_file_path_obj, file_dir_obj)
          if processed_code != 0:
              raise PdfConversionError(
                  message="MinerU解析PDF失败",
                  node_name=self.name
              )
          else:
              self.logger.info("PDF 转换为 Markdown 成功")
          # 3.获取pdf文档解析之后生成的md文档的path
          md_path = self._get_md_path(import_file_path_obj, file_dir_obj)
  ```

- 定义`_get_md_path`方法，获取pdf文档解析之后产生的md文档路径，返回Path对象

  ```python
  def _get_md_path(self, import_file_path: Path, file_dir_path: Path):
      # 1.获取导入的pdf文件名
      pdf_stem = import_file_path.stem
      # 2.拼接MinerU处理后的md文件路径，构建Path对象
      # MinerU默认输出路径: {output_dir}/{pdf_name}/auto/{pdf_name}.md
      md_path = file_dir_path / pdf_stem / "auto" / f"{pdf_stem}.md"
      # 3.验证文件是否存在，如果不存在继续在预期路径和附录中尝试查找
      if not md_path.exists():
          self.logger.warning(f"预期路径不存在: {md_path}")
          # 尝试其他可能的路径
          alternative_paths = [
              file_dir_path / pdf_stem / f"{pdf_stem}.md",  # 没有auto子目录
              file_dir_path / f"{pdf_stem}.md",  # 直接在输出目录
          ]
  
          found = False
          for alt_path in alternative_paths:
              if alt_path.exists():
                  md_path = alt_path
                  self.logger.info(f"在备用路径找到Markdown文件: {alt_path}")
                  found = True
                  break
  
          if not found:
              # 递归搜索.md文件
              self.logger.warning(f"在目录 {file_dir_path} 中递归搜索Markdown文件...")
              md_files = list(file_dir_path.rglob("*.md"))
              if md_files:
                  md_path = md_files[0]
                  self.logger.info(f"找到Markdown文件: {md_path}")
              else:
                  raise FileProcessingError(
                      message=f"在目录 {file_dir_path} 及其子目录中未找到任何Markdown文件",
                      node_name=self.name
                  )
      self.logger.info(f"Markdown文件路径: {md_path}")
      self.logger.info(f"文件大小: {md_path.stat().st_size / 1024:.2f} KB")
      return str(md_path)
  ```

### Step4—处理并返回state

- process方法：

  ```python
      def process(self, state: ImportGraphState) -> ImportGraphState:
          # 1.从state中获取文件路径和文件目录
          import_file_path_obj, file_dir_obj = self._validate_state(state)
          # 2.利用MinerU工具解析pdf
          processed_code = self._excute_mineru(import_file_path_obj, file_dir_obj)
          if processed_code != 0:
              raise PdfConversionError(
                  message="MinerU解析PDF失败",
                  node_name=self.name
              )
          else:
              self.logger.info("PDF 转换为 Markdown 成功")
          # 3.获取pdf文档解析之后生成的md文档的path
          md_path = self._get_md_path(import_file_path_obj, file_dir_obj)
  
          # 4.更新state字典的md_path,返回state
          state['md_path'] = md_path
          return state
  ```



## 2.2 完整代码

```python
# knowledge/processor/import_process/nodes/pdf_to_md_node.py

import logging
import subprocess
import time
from pathlib import Path
from typing import Tuple

from knowledge.processor.import_process.base import BaseNode, setup_logging
from knowledge.processor.import_process.exceptions import ValidationError, PdfConversionError, FileProcessingError
from knowledge.processor.import_process.state import ImportGraphState

class PdfToMdNode(BaseNode):
    """
    PDF 转换为 Markdown 节点
    """
    name = "pdf_to_md_node"

    def process(self, state: ImportGraphState) -> ImportGraphState:
        # 1.从state中获取文件路径和文件目录
        import_file_path_obj, file_dir_obj = self._validate_state(state)
        # 2.利用MinerU工具解析pdf
        processed_code = self._excute_mineru(import_file_path_obj, file_dir_obj)
        if processed_code != 0:
            raise PdfConversionError(
                message="MinerU解析PDF失败",
                node_name=self.name
            )
        else:
            self.logger.info("PDF 转换为 Markdown 成功")
        # 3.获取pdf文档解析之后生成的md文档的path
        md_path = self._get_md_path(import_file_path_obj, file_dir_obj)

        # 4.更新state字典的md_path,返回state
        state['md_path'] = md_path
        return state


    def _validate_state(self, state: ImportGraphState) -> Tuple[Path, Path]:
        # 1.获取state中的导入文件路径、导入文件所在目录
        import_file_path = state.get('import_file_path', '')
        file_dir = state.get('file_dir', '')

        # 2.标准化文件路径为Path对象
        import_file_path_obj = Path(import_file_path)

        # 3.校验导入的文件是否存在，如果不存在则抛出异常
        if not import_file_path_obj.exists():
            raise ValidationError(
                message="文件不存在",
                node_name=self.name
            )

        # 4.标准化文件目录为Path对象
        file_dir_obj = Path(file_dir)

        # 5.返回输入文件和输出目录的Path对象
        return import_file_path_obj, file_dir_obj

    def _excute_mineru(self, import_file_path: Path, file_dir_path: Path):
        """
        使用MinerU对文档进行处理

        Args:
            import_file_path: 输入文件
            file_dir_path:  输出目录

        Returns:
            子进程处理状态码
        """
        # 1.构建cmd命令:mineru -p <input_path> -o <output_path> -b pipeline --source local
        cmd = [
            "mineru",
            "-p", str(import_file_path),
            "-o", str(file_dir_path),
            "-b", "pipeline",
            "--source", "local",
            "--device", "cpu"
        ]
        start_time = time.time()
        # 2.执行cmd命令（启动一个子进程执行命令，需要导入：import subprocess）
        process = subprocess.Popen(
            args=cmd,
            stdout=subprocess.PIPE,  # 获取命令的日志输出
            # stderr=subprocess.PIPE,  # 获取命令的错误输出
            text=True,  # 获取命令的输出为文本
            encoding="utf-8",  # 设置编码格式
            errors="replace",  # 忽略编码错误
            bufsize=1,  # 设置缓冲区大小(设置为1可以一行一行输出)
        )

        # 3.获取日志信息（持续输出日志，建议能够使用GPU加速测试）
        for line in process.stdout:
            self.logger.info(f"MinerU 产生的日志:{line}")

        # 4.等待子进程执行结束，获取状态码
        processed_code = process.wait()
        end_time = time.time()

        if processed_code == 0:
            self.logger.info(f"MinerU解析PDF成功，耗时:{end_time - start_time}秒")
        else:
            self.logger.error(f"MinerU解析PDF失败，错误码:{processed_code}")

        # 5.返回子进程执行结果
        return processed_code

    def _get_md_path(self, import_file_path: Path, file_dir_path: Path):
        """
           获取MinerU生成的Markdown文件路径

           MinerU输出结构:
           {file_dir_path}/{pdf_stem}/auto/{pdf_stem}.md

           Args:
               import_file_path: PDF输入文件路径
               file_dir_path: 输出目录路径

           Returns:
               Markdown文件的路径
       """
        # 1.获取导入的pdf文件名
        pdf_stem = import_file_path.stem
        # 2.拼接MinerU处理后的md文件路径，构建Path对象
        # MinerU默认输出路径: {output_dir}/{pdf_name}/auto/{pdf_name}.md
        md_path = file_dir_path / pdf_stem / "auto" / f"{pdf_stem}.md"
        # 3.验证文件是否存在，如果不存在继续在预期路径和附录中尝试查找
        if not md_path.exists():
            self.logger.warning(f"预期路径不存在: {md_path}")
            # 尝试其他可能的路径
            alternative_paths = [
                file_dir_path / pdf_stem / f"{pdf_stem}.md",  # 没有auto子目录
                file_dir_path / f"{pdf_stem}.md",  # 直接在输出目录
            ]

            found = False
            for alt_path in alternative_paths:
                if alt_path.exists():
                    md_path = alt_path
                    self.logger.info(f"在备用路径找到Markdown文件: {alt_path}")
                    found = True
                    break

            if not found:
                # 递归搜索.md文件
                self.logger.warning(f"在目录 {file_dir_path} 中递归搜索Markdown文件...")
                md_files = list(file_dir_path.rglob("*.md"))
                if md_files:
                    md_path = md_files[0]
                    self.logger.info(f"找到Markdown文件: {md_path}")
                else:
                    raise FileProcessingError(
                        message=f"在目录 {file_dir_path} 及其子目录中未找到任何Markdown文件",
                        node_name=self.name
                    )
        self.logger.info(f"Markdown文件路径: {md_path}")
        self.logger.info(f"文件大小: {md_path.stat().st_size / 1024:.2f} KB")
        return str(md_path)

if __name__ == "__main__":
    setup_logging(logging.DEBUG)
    state = {
        "file_dir":r"F:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir",
        "import_file_path":r"F:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用.pdf"
    }
    pdf_to_md_node = PdfToMdNode()
    result = pdf_to_md_node.process(state)
    import json
    json_str = json.dumps(result, ensure_ascii=False, indent=4)
    print(json_str)
```

## 2.3 节点测试

```python
if __name__ == "__main__":
    setup_logging(logging.DEBUG)
    state = {
        "file_dir":r"E:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir",
        "import_file_path":r"E:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用.pdf"
    }
    pdf_to_md_node = PdfToMdNode()
    result = pdf_to_md_node.process(state)
    json_str = json.dumps(result, ensure_ascii=False, indent=4)
    print(json_str)
```

![image-20260428082055852](imgs/image-20260428082055852.png)

![image-20260520152036558](imgs/image-20260520152036558.png)
