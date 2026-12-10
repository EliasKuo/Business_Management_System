
import streamlit as st
from database import SessionLocal, Product, ProductUnit

st.set_page_config(page_title="單位設定", page_icon="📏", layout="wide")
st.title("📏 商品單位設定")
st.caption("可建立多層包裝單位，系統會自動換算成基本庫存單位。")


def get_unit_map(db, product_id):
    units = db.query(ProductUnit).filter(
        ProductUnit.product_id == product_id
    ).order_by(ProductUnit.id).all()
    return {unit.id: unit for unit in units}


def get_base_factor(unit_id, unit_map, base_unit):
    """計算 1 個指定單位等於多少基本單位。"""
    unit = unit_map.get(unit_id)
    if unit is None:
        raise ValueError("找不到指定單位。")

    factor = unit.conversion_factor
    parent_id = unit.parent_unit_id
    visited = {unit_id}

    while parent_id is not None:
        if parent_id in visited:
            raise ValueError("單位換算關係出現循環，請檢查設定。")

        visited.add(parent_id)
        parent = unit_map.get(parent_id)

        if parent is None:
            raise ValueError("找不到上一層單位。")

        factor *= parent.conversion_factor
        parent_id = parent.parent_unit_id

    return factor


def get_descendants(unit_id, unit_map):
    """取得某個單位底下的所有子單位。"""
    result = set()
    changed = True

    while changed:
        changed = False
        for unit in unit_map.values():
            if unit.parent_unit_id == unit_id or unit.parent_unit_id in result:
                if unit.id not in result:
                    result.add(unit.id)
                    changed = True

    return result


db = SessionLocal()

try:
    products = db.query(Product).order_by(Product.name).all()

    if not products:
        st.info("目前沒有商品，請先到商品管理新增商品。")
        st.stop()

    product_options = {
        f"{product.name}（基本單位：{product.unit}）": product.id
        for product in products
    }

    selected_label = st.selectbox(
        "選擇商品",
        list(product_options.keys())
    )

    product_id = product_options[selected_label]
    product = db.query(Product).filter(
        Product.id == product_id
    ).first()

    st.divider()

    st.subheader("一、基本庫存單位")
    st.caption("所有庫存最終都會換算成這個單位。")

    new_base_unit = st.text_input(
        "基本單位",
        value=product.unit or "個",
        key=f"base_{product.id}"
    ).strip()

    if st.button("儲存基本單位"):
        if not new_base_unit:
            st.error("基本單位不能空白。")
        elif new_base_unit != product.unit:
            movements_exist = False

            # 有庫存異動紀錄後，不允許直接更改基本單位
            from database import InventoryMovement
            movements_exist = db.query(InventoryMovement).filter(
                InventoryMovement.product_id == product.id
            ).first() is not None

            if movements_exist:
                st.error(
                    "這個商品已經有庫存異動紀錄，"
                    "不能直接更改基本單位，以免歷史庫存計算錯誤。"
                )
            else:
                product.unit = new_base_unit
                db.commit()
                st.success("基本單位已更新。")
                st.rerun()
        else:
            st.info("基本單位沒有變更。")

    st.caption(f"目前基本單位：{product.unit}")

    unit_map = get_unit_map(db, product.id)

    st.divider()
    st.subheader("二、新增包裝單位")

    parent_options = {
        f"{product.unit}（基本單位）": None
    }

    for unit in unit_map.values():
        parent_options[unit.unit_name] = unit.id

    with st.form("add_unit_form"):
        new_unit_name = st.text_input(
            "新單位名稱",
            placeholder="例如：手、箱、大箱"
        ).strip()

        parent_label = st.selectbox(
            "這個單位是以哪個單位計算？",
            list(parent_options.keys())
        )

        conversion_factor = st.number_input(
            f"1 個新單位等於多少「{parent_label.split('（')[0]}」？",
            min_value=1,
            value=1,
            step=1
        )

        add_submitted = st.form_submit_button("新增單位")

        if add_submitted:
            if not new_unit_name:
                st.error("請輸入單位名稱。")
            elif new_unit_name == product.unit:
                st.error("新單位不能與基本單位相同。")
            elif any(
                unit.unit_name == new_unit_name
                for unit in unit_map.values()
            ):
                st.error("這個商品已經有相同名稱的單位。")
            else:
                new_unit = ProductUnit(
                    product_id=product.id,
                    unit_name=new_unit_name,
                    conversion_factor=int(conversion_factor),
                    parent_unit_id=parent_options[parent_label]
                )
                db.add(new_unit)
                db.commit()
                st.success(f"已新增單位：{new_unit_name}")
                st.rerun()

    st.divider()
    st.subheader("三、修改現有單位")

    if unit_map:
        edit_options = {
            unit.unit_name: unit.id
            for unit in unit_map.values()
        }

        edit_name = st.selectbox(
            "選擇要修改的單位",
            list(edit_options.keys())
        )

        edit_id = edit_options[edit_name]
        edit_unit = unit_map[edit_id]

        descendants = get_descendants(edit_id, unit_map)
        forbidden_ids = descendants | {edit_id}

        edit_parent_options = {
            f"{product.unit}（基本單位）": None
        }

        for unit in unit_map.values():
            if unit.id not in forbidden_ids:
                edit_parent_options[unit.unit_name] = unit.id

        current_parent_label = next(
            (
                label for label, value in edit_parent_options.items()
                if value == edit_unit.parent_unit_id
            ),
            f"{product.unit}（基本單位）"
        )

        with st.form("edit_unit_form"):
            edited_name = st.text_input(
                "單位名稱",
                value=edit_unit.unit_name
            ).strip()

            edited_parent_label = st.selectbox(
                "上一層單位",
                list(edit_parent_options.keys()),
                index=list(edit_parent_options.keys()).index(
                    current_parent_label
                )
            )

            edited_factor = st.number_input(
                "1 個此單位等於多少上一層單位？",
                min_value=1,
                value=int(edit_unit.conversion_factor),
                step=1
            )

            edit_submitted = st.form_submit_button("儲存修改")

            if edit_submitted:
                duplicate = any(
                    unit.unit_name == edited_name and unit.id != edit_id
                    for unit in unit_map.values()
                )

                if not edited_name:
                    st.error("單位名稱不能空白。")
                elif edited_name == product.unit:
                    st.error("單位名稱不能與基本單位相同。")
                elif duplicate:
                    st.error("這個商品已經有相同名稱的單位。")
                else:
                    edit_unit.unit_name = edited_name
                    edit_unit.conversion_factor = int(edited_factor)
                    edit_unit.parent_unit_id = edit_parent_options[
                        edited_parent_label
                    ]
                    db.commit()
                    st.success("單位設定已更新。")
                    st.rerun()

    else:
        st.info("尚未設定其他包裝單位。")

    st.divider()
    st.subheader("四、目前完整單位換算")

    if unit_map:
        for unit in unit_map.values():
            try:
                total_factor = get_base_factor(
                    unit.id, unit_map, product.unit
                )

                if unit.parent_unit_id is None:
                    parent_name = product.unit
                else:
                    parent_name = unit_map[
                        unit.parent_unit_id
                    ].unit_name

                st.write(
                    f"**1 {unit.unit_name} = "
                    f"{unit.conversion_factor} {parent_name}**"
                    f"（合計 {total_factor} {product.unit}）"
                )

            except (ValueError, KeyError) as error:
                st.error(f"{unit.unit_name}：{error}")

        st.info(
            "以上換算會自動沿著上一層單位計算，"
            "最終統一換算成基本庫存單位。"
        )

    else:
        st.info("新增單位後，這裡會顯示完整換算關係。")

    st.divider()
    st.subheader("五、刪除單位")

    if unit_map:
        delete_options = {
            unit.unit_name: unit.id
            for unit in unit_map.values()
        }

        delete_name = st.selectbox(
            "選擇要刪除的單位",
            list(delete_options.keys()),
            key="delete_unit_select"
        )

        if st.button("刪除選定單位", type="secondary"):
            delete_id = delete_options[delete_name]
            delete_unit = unit_map[delete_id]
            children = [
                unit for unit in unit_map.values()
                if unit.parent_unit_id == delete_id
            ]

            if children:
                st.error(
                    "這個單位還有下一層單位："
                    + "、".join(unit.unit_name for unit in children)
                    + "。請先修改或刪除下一層單位。"
                )
            else:
                db.delete(delete_unit)
                db.commit()
                st.success("單位已刪除。")
                st.rerun()

finally:
    db.close()
