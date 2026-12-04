# 文档导入—入口节点（EntryNode）

## 1. 文档导入节点流程

```mermaid
graph TD
    START([START]) --> entry_node[entry_node  <br>入口节点, 判断文件类型]
    
    entry_node --> is_pdf{是否为PDF}
    
    is_pdf -- Y --> pdf_to_md[pdf_to_md_node <br>使用MinerU将PDF文档转MD文档]
    is_pdf -- N --> is_md{是否为MD}
    
    pdf_to_md --> md_img[md_img_node   <br>MD文档中图片处理和提取摘要]
    is_md -- Y --> md_img
    is_md -- N --> END([END])
    
    md_img --> spliter[document_spliter_node   <br>MD文档切分,块合并]
    spliter --> item_recognition[item_name_recognition_node   <br>识别商品名称]
    item_recognition --> embedding[embedding_chunks_node   <br>切片向量化]
    embedding --> import_milvus[import_milvus_node   <br>向量入库]
    import_milvus --> END
```



## 2. 入口节点说明

**节点位置**：知识库导入流程的第一个节点

**节点作用**：对创建的文件类型进行判断（pdf/md）

**节点处理步骤**：

- 获取导入的文件所在目录以及文件路径
- 校验文件目录或路径
- 校验文件类型  (from pathlib import Path)
- 获取文件标题
- 返回处理后的状态

```mermaid
graph 
    A[启动EntryNode入口节点] --> B[Step1: 获取文件路径]
    B --> C[Step2: 校验文件路径合法性]
    C --> D[Step3: 识别并校验文件类型]
   
    
    C -->|路径为空| G[抛出ValidationError]
    D -->|PDF文件| H[启用PDF处理标记]
    D -->|MD文件| I[启用MD处理标记]
    D -->|其他类型| G
    
    H --> E[Step4: 提取文件标题]
    I --> E[Step4: 提取文件标题]
    E --> F[Step5: 更新状态并返回]
```

## 3. 入口节点完整代码

```python
# knowledge/processor/import_process/nodes/entry_node.py

import json
from pathlib import Path

from knowledge.processor.import_process.base import BaseNode, setup_logging
from knowledge.processor.import_process.exceptions import ValidationError
from knowledge.processor.import_process.state import ImportGraphState


class EntryNode(BaseNode):
    """
    入口节点
    """
    name = "entry"

    def process(self, state:ImportGraphState)->ImportGraphState:
        """
        处理入口逻辑
        """
        # 1.获取导入的文件所在目录以及文件路径
        self.log_step("Step1","获取文件路径")
        file_dir = state['file_dir']
        import_file_path = state['import_file_path']

        # 2.校验文件目录或路径,如果不存在则抛出ValidationError异常
        self.log_step("Step2","校验文件路径")
        if not file_dir or not import_file_path:
            raise ValidationError("文件目录或路径不存在",self.name)

        # 3.校验文件类型  (导入Path: from pathlib import Path)
        self.log_step("Step3","校验文件类型")
        path = Path(import_file_path)
        if path.suffix.lower()  == ".pdf":
            state['is_pdf_read_enabled'] = True
            state['pdf_path'] = import_file_path
        elif path.suffix.lower() == ".md":
            state['is_md_read_enabled'] = True
            state['md_path'] = import_file_path
        else:
            raise ValidationError("不支持的文件类型",self.name)

        # 4.获取文件标题
        self.log_step("Step4","获取文件标题")
        state['file_title'] = path.stem

        # 5.返回处理后的状态
        return state

```

## 4. 入口节点测试

**测试1**：

```python
if __name__ == "__main__":
    setup_logging()
    state = {
        "file_dir":r"E:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir",
        "import_file_path":r"E:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用.pdf"
    }
    entry_node = EntryNode()
    result = entry_node.process(state)
    json_str = json.dumps(result, ensure_ascii= False,indent=4)
    print(json_str)
```

![image-20260427102649118](imgs/image-20260427102649118.png)

**测试2**：

```python
if __name__ == "__main__":
    setup_logging()
    state = {
        "file_dir":r"E:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir",
        "import_file_path":r"E:\ws_python\shopkeeper_brain\knowledge\processor\import_process\import_temp_dir\万用表RS-12的使用.pdf"
    }
    entry_node = EntryNode()
    result = entry_node(state)
    json_str = json.dumps(result, ensure_ascii= False,indent=4)
    print(json_str)
```

![image-20260427102750220](imgs/image-20260427102750220.png)



# 