我建议采用：

> **编号_中文对象拼音**

LabelMe 里的 label 就填这个，例如：

```text
001_beibi_shangceng
004_beibi_zhongceng_jianmei_yuangongkan
023_shijia_duobao_erfo_bingzuo_ticai
```

后续裁剪出来的图片可以命名为：

```text
yg38_001_beibi_shangceng.png
yg38_004_beibi_zhongceng_jianmei_yuangongkan.png
yg38_023_shijia_duobao_erfo_bingzuo_ticai.png
```

这样文件名里既有编号，也有拼音，比较适合批量处理。

---

# 一、28个对象命名方案

## A. 区域/层级对象

1. 北壁上层
   `001_beibi_shangceng`

2. 北壁中层
   `002_beibi_zhongceng`

3. 北壁下层
   `003_beibi_xiaceng`

---

## B. 佛龛对象

4. 北壁中层尖楣圆拱龛
   `004_beibi_zhongceng_jianmei_yuangongkan`

---

## C. 造像/造像组合对象

5. 北壁上层供养像
   `005_beibi_shangceng_gongyangxiang`

6. 释迦佛、多宝佛
   `006_shijiafo_duobaofo`

7. 龛楣禅定小坐佛
   `007_kanmei_chanding_xiaozuofo`

8. 主龛胁侍菩萨
   `008_zhukan_xieshi_pusa`

9. 西侧倚坐佛
   `009_xice_yizuofo`

10. 西侧胡跪童子
    `010_xice_hugui_tongzi`

11. 西侧立菩萨
    `011_xice_li_pusa`

12. 释迦涅槃主像
    `012_shijia_niepan_zhuxiang`

13. 涅槃上层五弟子
    `013_niepan_shangceng_wu_dizi`

14. 涅槃中层举哀弟子
    `014_niepan_zhongceng_juai_dizi`

15. 须跋陀罗造像
    `015_xubatuoluo_zaoxiang`

16. 涅槃下层六身伎乐
    `016_niepan_xiaceng_liushen_jiyue`

17. 下层幢倒乐神
    `017_xiaceng_chuangdao_leshen`

18. 幢倒乐神旁伴奏伎乐
    `018_chuangdao_leshenpang_banzou_jiyue`

19. 乘象投胎菩萨及持伞侍从
    `019_chengxiang_toutai_pusa_chisan_shicong`

20. 踰城出家太子及持伞侍从
    `020_yucheng_chujia_taizi_chisan_shicong`

21. 下层男供养人、持香炉弟子、僮仆
    `021_xiaceng_nan_gongyangren_chixianglu_dizi_tongpu`

22. 下层女供养人、托钵弟子、随侍
    `022_xiaceng_nv_gongyangren_tuobo_dizi_suishi`

---

## D. 题材/故事对象

23. 释迦、多宝二佛并坐题材
    `023_shijia_duobao_erfo_bingzuo_ticai`

24. 罗睺罗因缘故事
    `024_luohouluo_yinyuan_gushi`

25. 释迦涅槃故事
    `025_shijia_niepan_gushi`

26. 乘象投胎故事
    `026_chengxiang_toutai_gushi`

27. 踰城出家故事
    `027_yucheng_chujia_gushi`

28. 幢倒乐神 / 百戏世俗供养题材
    `028_chuangdao_leshen_baixi_shisu_gongyang_ticai`

---

# 二、LabelMe里怎么填

你用 LabelMe 时，每标一个区域，label 直接填上面的名字。

比如你在北壁图像上框选“释迦、多宝二佛并坐题材”，label 就填：

```text
023_shijia_duobao_erfo_bingzuo_ticai
```

如果同一个对象在多张图里都标了，可以保持同一个 label，不要改名。

如果同一类对象有多个局部，比如“龛楣禅定小坐佛”你想单独裁剪九尊中的每一尊，可以加后缀：

```text
007_kanmei_chanding_xiaozuofo_01
007_kanmei_chanding_xiaozuofo_02
...
007_kanmei_chanding_xiaozuofo_09
```

但第一版我建议先标“整体区域”，不要拆得太细。

---

# 三、LabelMe输出大概是什么

直接用 Rectangle（矩形框） 工具，只需要拖出一个框，LabelMe 保存后一般会生成一个和图片同名的 `.json` 文件，例如：

```text
beibi.jpg
beibi.json
```

JSON 里会保存每个标注对象的名称和坐标，大概长这样：

```json
{
  "imagePath": "beibi.jpg",
  "shapes": [
    {
      "label": "004_beibi_zhongceng_jianmei_yuangongkan",
      "points": [
        [120.5, 80.3],
        [430.0, 360.4]
      ],
      "shape_type": "rectangle"
    }
  ]
}
```

也就是说，你只需要保证：

1. label 填统一命名；
2. 每个对象用两个点标出来；
3. 保存 JSON；
4. 后续用脚本读取 JSON，把对应区域裁剪出来。
