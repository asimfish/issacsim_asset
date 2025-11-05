# Asset 目录

这个目录用于存放项目的资源文件。

## 目录结构建议

```
asset/
├── models/          # 3D模型文件
│   ├── characters/  # 角色模型
│   ├── props/       # 道具模型
│   └── environments/# 环境模型
├── materials/       # 材质文件
├── textures/        # 纹理图片
├── animations/      # 动画文件
└── scenes/          # 场景文件
```

## 命名规范

- 使用小写字母和下划线：`my_model.usd`
- 使用有意义的名称：`beaker_500ml.usd` 而不是 `model1.usd`
- 版本号使用后缀：`bottle_v1.usd`, `bottle_v2.usd`
- 对于变体，使用描述性后缀：`cup_red.usd`, `cup_blue.usd`

## 文件组织原则

1. **按类型分类**：将相似的资源放在一起
2. **保持整洁**：定期清理不用的文件
3. **版本控制**：重要的修改保留版本记录
4. **文档说明**：为复杂的资源添加说明文档

## 使用示例

```python
# 在USD中引用asset目录中的文件
from pxr import Usd, UsdGeom

stage = Usd.Stage.Open("asset/models/beaker.usd")
# ... 进行操作
```

## 注意事项

- 提交前检查文件大小，避免提交过大的文件
- 考虑使用 Git LFS 管理大型二进制文件
- 保持目录结构的一致性
- 添加适当的 .gitignore 规则

