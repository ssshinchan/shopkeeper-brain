# Milvus 三种相似度度量实例演算

> 设 2 维向量，直观计算

查询向量
$$
A=(3,4)
$$


候选向量 
$$
B_1 = (6,8)   \\   B_2=(-3,-4)   \\  B_3=(4,3)
$$
<img src="imgs/image-20260605015124566.png" style="zoom:15"/>

前置模长计算：
$$
\begin{align}
||A|| &= \sqrt{3^2+4^2}=5 \\
||B_1|| &= \sqrt{6^2+8^2}=10 \\
||B_2|| &= \sqrt{(-3)^2+(-4)^2}=5 \\
||B_3|| &= \sqrt{4^2+3^2}=5
\end{align}
$$

## 一、COSINE 余弦相似度

> 只看夹角方向，忽略向量长度  [-1,1]

公式：
$$
\cos\theta=\frac{\boldsymbol a\cdot \boldsymbol b}{||\boldsymbol a||\cdot||\boldsymbol b||}= \frac{\sum_{i=1}^n a_ib_i}{||\boldsymbol a||\cdot||\boldsymbol b||}
$$

计算余弦相似度：
$$
\cos(A,B_1)=\frac{50}{5\times10}= \boldsymbol{1}
\\
\cos(A,B_2)=\frac{-25}{5\times5}=\boldsymbol{-1}
\\
\cos(A,B_3)=\frac{24}{5\times5}=\boldsymbol{0.96}
$$
- **A & B1** 同向等比例缩放，方向完全一致，相似度满分；对应业务：`今天下雨` / `今天下雨下雨` 语义相同。

- **A & B2**方向完全相反，相似度最低。
- **A & B3**夹角很小，高度相似。

**适用场景：文本语义、Embedding检索，只关心语义方向，不受文本长短影响。**

## 二、IP 内积

> 兼顾方向 + 向量模长

公式：
$$
IP(\boldsymbol a,\boldsymbol b)=\sum_{i=1}^n a_i b_i
$$

$$
\begin{align}
IP(A\cdot B_1) &= 3\times6+4\times8=\boldsymbol{50} \\
IP(A\cdot B_2) &= 3\times(-3)+4\times(-4)=\boldsymbol{-25} \\
IP(A\cdot B_3) &= 3\times4+4\times3=\boldsymbol{24}
\end{align}
$$
相似度排序：
$$
B_1(50) > B_3(24) > B_2(-25)
$$
同向前提下向量越长、内积分数越高；业务：CLIP图像特征、推荐召回，**向量模代表特征置信度**，高置信样本优先召回。

**适用场景：模型原生Embedding、个性化推荐召回。**

## 三、L2 欧式距离

> N维空间直线距离，数值越小越相似

公式：
$$
L2(\boldsymbol a,\boldsymbol b)=\sqrt{\sum_{i=1}^n (a_i-b_i)^2}
$$

$$
\begin{align}
L2(A,B_1) &= \sqrt{(3-6)^2+(4-8)^2}=\sqrt{3^2+4^2}=\boldsymbol5 \\
L2(A,B_2) &= \sqrt{(3+3)^2+(4+4)^2}=\sqrt{6^2+8^2}=\boldsymbol{10} \\
L2(A,B_3) &= \sqrt{(3-4)^2+(4-3)^2}=\sqrt{1+1}=\boldsymbol{\sqrt2\approx1.414}
\end{align}
$$
距离排序：
$$
B_3(1.414)<B_1(5)<B_2(10)
$$
`空间物理远近决定相似度，向量幅值携带物理信息；业务：原始图片像素、坐标类特征检索。`

**适用场景：像素特征、物理坐标、未归一化原始数值特征。**

## 四、向量归一化后三者等价验证
把所有向量除以自身模长做归一化：
$$
A_{norm}=(\tfrac35,\tfrac45),\quad B_{1norm}=(\tfrac6{10},\tfrac8{10})=(\tfrac35,\tfrac45)
$$

1. 归一化IP：
   $$
   A_{norm}\cdot B_{1norm}=1
   $$
   
2. 归一化L2：
   $$
   \sqrt{(0)^2+(0)^2}=0
   $$
   

结论：L2 最小 = 余弦最大 = IP 最大 ， **全量向量L2归一化后，L2、IP、COSINE三者召回排序完全一致**

## 五、选型汇总
|度量|核心关注点|优选业务|
| ---- | ---- | ---- |
|COSINE|仅向量夹角（方向）|文本、语义向量检索|
|IP|方向+向量模长（置信权重）|CLIP、推荐系统Embedding|
|L2|空间物理距离（幅值+方向）|原始像素、坐标、数值特征|