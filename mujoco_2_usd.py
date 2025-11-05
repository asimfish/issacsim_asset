#!/usr/bin/env python3
"""
将 MuJoCo 模型转换为 USD 格式供 Isaac Sim 使用
"""

from pxr import Usd, UsdGeom, UsdPhysics, UsdShade, Sdf, Gf, Vt
import xml.etree.ElementTree as ET
import os

def parse_mujoco_xml(xml_path):
    """解析 MuJoCo XML 文件"""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    
    data = {
        'meshes': {},
        'textures': {},
        'materials': {},
        'collision_mesh': None,
        'visual_mesh': None,
        'physics': {}
    }
    
    # 解析资产
    asset = root.find('asset')
    if asset is not None:
        for texture in asset.findall('texture'):
            name = texture.get('name')
            file = texture.get('file')
            data['textures'][name] = file
        
        for material in asset.findall('material'):
            name = material.get('name')
            texture = material.get('texture')
            specular = material.get('specular', '0.5')
            data['materials'][name] = {
                'texture': texture,
                'specular': float(specular)
            }
        
        for mesh in asset.findall('mesh'):
            name = mesh.get('name')
            file = mesh.get('file')
            data['meshes'][name] = file
            
            if 'collision' in name:
                data['collision_mesh'] = name
            elif 'vis' in name:
                data['visual_mesh'] = name
    
    # 解析物理属性
    worldbody = root.find('worldbody')
    if worldbody is not None:
        obj_body = worldbody.find('.//body[@name="object"]')
        if obj_body is not None:
            visual_geom = obj_body.find('geom[@class="visual"]')
            if visual_geom is not None:
                friction = visual_geom.get('friction', '0.95 0.3 0.1')
                data['physics']['friction'] = [float(x) for x in friction.split()][0]
                data['physics']['material'] = visual_geom.get('material')
    
    # 从 default 中获取密度
    default = root.find('.//default[@class="collision"]')
    if default is not None:
        collision_geom = default.find('geom')
        if collision_geom is not None:
            density = collision_geom.get('density', '1000')
            data['physics']['density'] = float(density)
    
    return data

def create_usd_asset(mujoco_data, input_dir, output_path):
    """创建 USD 资产"""
    
    # 创建 USD stage
    stage = Usd.Stage.CreateNew(output_path)
    
    # 设置单位为米和 Z-up（Isaac Sim 标准）
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    
    # 创建根 Xform
    root_prim = UsdGeom.Xform.Define(stage, '/cups')
    stage.SetDefaultPrim(root_prim.GetPrim())
    
    # 启用物理场景
    scene = UsdPhysics.Scene.Define(stage, '/physicsScene')
    scene.CreateGravityDirectionAttr().Set(Gf.Vec3f(0.0, 0.0, -1.0))
    scene.CreateGravityMagnitudeAttr().Set(9.81)
    
    # 创建视觉网格
    if mujoco_data['visual_mesh']:
        visual_mesh_path = mujoco_data['meshes'][mujoco_data['visual_mesh']]
        visual_mesh_full_path = os.path.join(input_dir, visual_mesh_path)
        
        # 创建视觉几何体
        visual_prim_path = '/cups/visual'
        visual_mesh = UsdGeom.Mesh.Define(stage, visual_prim_path)
        
        # 引用 OBJ 文件（通过 payload）
        references = visual_mesh.GetPrim().GetReferences()
        references.AddReference(f'./{visual_mesh_path}')
        
        # 创建材质
        material_path = '/cups/Looks/cups_material'
        material = UsdShade.Material.Define(stage, material_path)
        
        # 创建 PBR Shader
        shader = UsdShade.Shader.Define(stage, f'{material_path}/PBRShader')
        shader.CreateIdAttr('UsdPreviewSurface')
        
        # 设置材质属性
        mat_name = mujoco_data['physics'].get('material')
        if mat_name and mat_name in mujoco_data['materials']:
            mat_data = mujoco_data['materials'][mat_name]
            specular = mat_data.get('specular', 0.5)
            
            shader.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(1.0 - specular)
            shader.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(0.0)
            
            # 添加纹理
            if mat_data['texture'] in mujoco_data['textures']:
                texture_path = mujoco_data['textures'][mat_data['texture']]
                texture_full_path = os.path.join(input_dir, texture_path)
                
                # 创建纹理读取器
                tex_reader = UsdShade.Shader.Define(stage, f'{material_path}/diffuseTexture')
                tex_reader.CreateIdAttr('UsdUVTexture')
                tex_reader.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(f'./{texture_path}')
                tex_reader.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('sRGB')
                tex_reader.CreateOutput('rgb', Sdf.ValueTypeNames.Float3)
                
                # 连接纹理到 shader
                diffuse_input = shader.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f)
                diffuse_input.ConnectToSource(tex_reader.ConnectableAPI(), 'rgb')
        
        # 连接 shader 输出到材质
        shader.CreateOutput('surface', Sdf.ValueTypeNames.Token)
        material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), 'surface')
        
        # 绑定材质到视觉网格
        UsdShade.MaterialBindingAPI(visual_mesh).Bind(material)
    
    # 创建碰撞网格
    if mujoco_data['collision_mesh']:
        collision_mesh_path = mujoco_data['meshes'][mujoco_data['collision_mesh']]
        collision_mesh_full_path = os.path.join(input_dir, collision_mesh_path)
        
        # 创建碰撞几何体
        collision_prim_path = '/cups/collision'
        collision_mesh = UsdGeom.Mesh.Define(stage, collision_prim_path)
        
        # 引用 OBJ 文件
        references = collision_mesh.GetPrim().GetReferences()
        references.AddReference(f'./{collision_mesh_path}')
        
        # 添加碰撞 API
        collision_api = UsdPhysics.CollisionAPI.Apply(collision_mesh.GetPrim())
        
        # 设置为凸包近似
        mesh_collision_api = UsdPhysics.MeshCollisionAPI.Apply(collision_mesh.GetPrim())
        mesh_collision_api.CreateApproximationAttr().Set('convexHull')
    
    # 为根节点添加刚体和质量属性
    rigid_body_api = UsdPhysics.RigidBodyAPI.Apply(root_prim.GetPrim())
    
    # 设置质量（基于密度和体积的估算）
    mass_api = UsdPhysics.MassAPI.Apply(root_prim.GetPrim())
    density = mujoco_data['physics'].get('density', 1000.0)
    # 估算质量（假设体积为典型杯子大小）
    estimated_mass = density * 0.0001  # 假设 100 cm³
    mass_api.CreateMassAttr().Set(estimated_mass)
    
    # 添加物理材质
    physics_material_path = '/cups/PhysicsMaterial'
    physics_material = UsdPhysics.MaterialAPI.Apply(
        stage.DefinePrim(physics_material_path, 'Material')
    )
    
    # 设置摩擦系数
    friction = mujoco_data['physics'].get('friction', 0.95)
    physics_material.CreateStaticFrictionAttr().Set(friction)
    physics_material.CreateDynamicFrictionAttr().Set(friction * 0.8)
    physics_material.CreateRestitutionAttr().Set(0.1)
    
    # 将物理材质绑定到碰撞体
    if mujoco_data['collision_mesh']:
        collision_prim_path = '/cups/collision'
        collision_prim = stage.GetPrimAtPath(collision_prim_path)
        if collision_prim:
            UsdShade.MaterialBindingAPI(collision_prim).Bind(
                UsdShade.Material(stage.GetPrimAtPath(physics_material_path)),
                UsdShade.Tokens.weakerThanDescendants,
                'physics'
            )
    
    # 保存 USD 文件
    stage.GetRootLayer().Save()
    print(f"✓ USD 文件已创建: {output_path}")
    
    return output_path

def main():
    # 设置路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    xml_path = os.path.join(script_dir, 'model.xml')
    output_path = os.path.join(script_dir, 'b_cups.usd')
    
    print("=" * 70)
    print("        MuJoCo 到 USD 转换工具（二进制格式）")
    print("=" * 70)
    
    # 检查输入文件
    if not os.path.exists(xml_path):
        print(f"✗ 错误: 找不到 {xml_path}")
        return
    
    print(f"\n📄 解析 MuJoCo XML: {xml_path}")
    mujoco_data = parse_mujoco_xml(xml_path)
    
    print(f"\n📊 资产信息:")
    print(f"   • 视觉网格: {mujoco_data['visual_mesh']}")
    print(f"   • 碰撞网格: {mujoco_data['collision_mesh']}")
    print(f"   • 纹理数量: {len(mujoco_data['textures'])}")
    print(f"   • 材质数量: {len(mujoco_data['materials'])}")
    
    print(f"\n⚙️  物理属性:")
    print(f"   • 摩擦系数: {mujoco_data['physics'].get('friction', 'N/A')}")
    print(f"   • 密度: {mujoco_data['physics'].get('density', 'N/A')} kg/m³")
    
    print(f"\n🔄 创建 USD 资产（二进制格式）...")
    create_usd_asset(mujoco_data, script_dir, output_path)
    
    # 验证文件
    file_size = os.path.getsize(output_path)
    print(f"   文件大小: {file_size / 1024:.2f} KB")
    
    print(f"\n" + "=" * 70)
    print("✓ 转换完成！")
    print("=" * 70)
    
    print(f"\n📦 输出文件: {output_path}")
    print(f"\n📖 使用方法:")
    print(f"   1. 启动 NVIDIA Isaac Sim")
    print(f"   2. File → Open → 选择 {output_path}")
    print(f"   3. 或在场景中: Create → Add Reference → 选择该文件")
    
    print(f"\n💡 注意事项:")
    print(f"   • 该文件使用相对路径引用网格和纹理")
    print(f"   • 请确保目录结构完整（collision/, visuals/ 文件夹）")
    print(f"   • 碰撞和视觉使用相同的网格（简化配置）")
    print(f"   • 碰撞网格已配置为凸包近似（convexHull）")
    print(f"   • 物理材质包含摩擦、弹性和质量属性")
    print(f"   • 坐标系为 Z-up（Isaac Sim 标准）")
    print(f"   • 二进制格式 .usd 比文本格式 .usda 加载更快")
    
    print(f"\n🔧 如需修改物理属性，可以在 Isaac Sim 中:")
    print(f"   • 选中对象 → Property 面板")
    print(f"   • 调整 Physics → Rigid Body 参数")
    print(f"   • 调整 Physics → Collision 参数")
    
    print("=" * 70)

if __name__ == '__main__':
    main()

