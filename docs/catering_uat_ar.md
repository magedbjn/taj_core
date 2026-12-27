# دليل تجربة Catering على test1.com

هذا الدليل لفرع `feature/catering` على Frappe وERPNext v16. استخدم بيئة اختبار معزولة. التحديث يغيّر كود التطبيق على مستوى Bench ويشغّل الترحيل على test1.com فقط. احتفظ بنسخة قابلة للاستعادة من الموقع وكود الإصدار السابق.

## التحديث والفحص

نفّذ من مجلد Bench. يتوقف التحديث عند وجود تعديلات محلية أو تعارض في تاريخ الفرع.

```bash
(
set -e
cd ~/frappe-bench
test -z "$(git -C apps/taj_core status --porcelain)" || { echo "Local changes found"; exit 1; }
git -C apps/taj_core log -1 --oneline
git -C apps/taj_core fetch origin refs/heads/feature/catering:refs/remotes/origin/feature/catering
git -C apps/taj_core switch feature/catering
git -C apps/taj_core merge --ff-only origin/feature/catering
test "$(git -C apps/taj_core rev-parse HEAD)" = "$(git -C apps/taj_core rev-parse origin/feature/catering)"
bash apps/taj_core/scripts/catering_test1.sh update
)
```

وضع update يأخذ نسخة احتياطية تشمل الملفات ثم ينفذ الترحيل والبناء وتفريغ الذاكرة المؤقتة والتدقيق. أعد تشغيل الخدمات بالطريقة المعتمدة للبيئة عند الحاجة. أمر bench restart يؤثر على كامل Bench.

للفحص فقط شغّل الأمر الأول. للاختبارات البرمجية شغّل الثاني على موقع اختبار يسمح بـ run-tests.

```bash
cd ~/frappe-bench
bash apps/taj_core/scripts/catering_test1.sh audit
bash apps/taj_core/scripts/catering_test1.sh tests
```

راجع errors وstatus في الناتج حتى لو انتهى الأمر بنجاح. FAIL يتطلب معالجة الأخطاء. REVIEW يشير إلى محطات معطلة تحتاج مراجعة. PASS يخص فحص الهيكل والمراجع فقط. عند فشل الترحيل توقف واحتفظ بسجل الخطأ واستعد نسخة الموقع والملفات مع الإصدار السابق عند الحاجة.

## تسلسل الإدخال

1. عرّف الموسم والفترات والوجبات والمواقع والعملاء والبوفيهات.
2. راجع الأصناف ووحدات التحويل. عرّف محطات Catering المستقلة وحدد سعة الدورة ووحدتها قبل التفعيل. لا تفترض سعة Kettle.
3. أنشئ الأطباق والمواد وملفات الإنتاج عند الحاجة. اختبر معاينة الطبق والحصة الافتراضية.
4. أنشئ قائمة الطعام وحدد الفترة والوجبة والموقع. خصص الحصة في سطر الطبق المباشر ثم احفظ وأعد الفتح. تعتمد Batch Cook على الوصفة.
5. اربط القائمة بالمركز وراجع توزيع المستفيدين والتخصيص الموسمي. ولّد خطة تجريبية وراجع الإنتاج والشراء والصرف والتوزيع. تحقق من قواعد التقريب قبل تجميع الطلبات.
6. راجع تسليم المعدات وإرجاعها ومرتجعات الموسم بشكل منفصل.

## حالات القبول اليدوية

| الحالة | المتوقع دون زيادة |
|---|---|
| 600 شخص وحصة 0.5 كجم لكل شخص | 300 كجم قبل تقريب العبوات |
| تغيير الحصة في سطر واحد إلى 0.75 | 450 كجم مع بقاء الأصل 0.5 |
| مسح الحصة أو إدخال صفر | العودة للحصة الأساسية |
| سطر ماء عرفة وحده 4 عبوات لكل شخص و600 مستفيد | 2400 عبوة أو 100 كرتون سعة 24 عند التجميع |
| وجبة أخرى بحصة واحدة | 600 عبوة |
| صرف بوحدة الشراء ثم إلغاء الخيار | استعادة إعدادات الصرف المستقلة |
| محطة معطلة أو وحدة سعة غير متوافقة | إيقاف حساب التشغيل |

إذا كان المقصود أربع عبوات في اليوم كله، وزّع الإجمالي بين الوجبات. تكرار أربع في كل وجبة يكرر الاحتياج. قد يختلف مجموع العبوات المقربة لكل موقع عن التجميع قبل التقريب.

## فهرس المستندات والحقول المرتبطة

يعرض الجدول حقول الروابط والجداول الفرعية. اضغط على اسم المستند لعرض تعريف جميع حقوله. وجود تعريف جدول فرعي لا يعني أن نموذجًا رئيسيًا يستخدمه.

| المستند | النوع | الحقول وأهدافها |
|---|---|---|
| [Catering Attendance Adjustment](../taj_core/catering/doctype/catering_attendance_adjustment/catering_attendance_adjustment.json) | فرعي | service_period → Catering Service Period<br>meal_type → Catering Meal Type<br>client → Customer<br>served_client → Catering Client<br>buffet → Catering Buffet |
| [Catering Buffet](../taj_core/catering/doctype/catering_buffet/catering_buffet.json) | رئيسي | — |
| [Catering Center](../taj_core/catering/doctype/catering_center/catering_center.json) | رئيسي | catering_menu → Catering Menu<br>clients → Catering Center Client<br>buffets → Catering Center Buffet<br>attendance_adjustments → Catering Attendance Adjustment<br>location_splits → Catering Location Split |
| [Catering Center Buffet](../taj_core/catering/doctype/catering_center_buffet/catering_center_buffet.json) | فرعي | buffet → Catering Buffet<br>client → Catering Client |
| [Catering Center Client](../taj_core/catering/doctype/catering_center_client/catering_center_client.json) | فرعي | client → Catering Client |
| [Catering Client](../taj_core/catering/doctype/catering_client/catering_client.json) | رئيسي | billing_customer → Customer |
| [Catering Dish](../taj_core/catering/doctype/catering_dish/catering_dish.json) | رئيسي | default_section → Catering Menu Section<br>item_code → Item<br>serving_uom → UOM<br>serving_for_uom → UOM<br>purchase_uom → UOM<br>purchase_pack_content_uom → UOM<br>issue_uom → UOM<br>issue_conversion_uom → UOM<br>default_workstation → Catering Workstation<br>default_production_profile → Catering Production Profile<br>batch_driver_item → Item<br>batch_driver_uom → UOM<br>batch_driver_content_uom → UOM<br>batch_output_uom → UOM<br>handling_uom → UOM<br>handling_content_uom → UOM<br>output_uom → UOM<br>output_container_capacity_uom → UOM<br>output_approx_weight_uom → UOM<br>materials → Catering Dish Material<br>dish_type → Catering Dish Type<br>supply_mode → Catering Dish Supply Mode<br>main_operation → Catering Operation<br>default_uom → UOM<br>workstation_load_uom → UOM<br>output_container_uom → UOM |
| [Catering Dish Accessory](../taj_core/catering/doctype/catering_dish_accessory/catering_dish_accessory.json) | فرعي | item_code → Item<br>uom → UOM<br>for_uom → UOM |
| [Catering Dish Adjustment](../taj_core/catering/doctype/catering_dish_adjustment/catering_dish_adjustment.json) | فرعي | dish → Catering Dish<br>location → Catering Location<br>uom → UOM |
| [Catering Dish Material](../taj_core/catering/doctype/catering_dish_material/catering_dish_material.json) | فرعي | material_item → Item<br>uom → UOM<br>for_uom → UOM<br>full_batch_uom → UOM<br>full_batch_content_uom → UOM<br>purchase_uom → UOM<br>purchase_pack_content_uom → UOM<br>issue_uom → UOM<br>issue_conversion_uom → UOM<br>receiving_capacity_uom → UOM<br>base_receiving_uom → UOM<br>small_pack_uom → UOM<br>large_pack_uom → UOM<br>workstation → Catering Workstation<br>operation → Catering Operation<br>recipe_load_conversion_uom → UOM |
| [Catering Dish Operation](../taj_core/catering/doctype/catering_dish_operation/catering_dish_operation.json) | فرعي | operation → Catering Operation<br>workstation → Catering Workstation<br>capacity_uom → UOM<br>run_basis_item → Item |
| [Catering Dish Supply Mode](../taj_core/catering/doctype/catering_dish_supply_mode/catering_dish_supply_mode.json) | رئيسي | — |
| [Catering Dish Type](../taj_core/catering/doctype/catering_dish_type/catering_dish_type.json) | رئيسي | default_row_type → Catering Menu Row Type |
| [Catering Equipment](../taj_core/catering/doctype/catering_equipment/catering_equipment.json) | رئيسي | — |
| [Catering Equipment Delivery](../taj_core/catering/doctype/catering_equipment_delivery/catering_equipment_delivery.json) | رئيسي | center → Catering Center<br>delivered_by → User<br>items → Catering Equipment Delivery Item<br>amended_from → Catering Equipment Delivery |
| [Catering Equipment Delivery Item](../taj_core/catering/doctype/catering_equipment_delivery_item/catering_equipment_delivery_item.json) | فرعي | equipment → Catering Equipment<br>serial_no → Catering Equipment Unit |
| [Catering Equipment Return](../taj_core/catering/doctype/catering_equipment_return/catering_equipment_return.json) | رئيسي | delivery → Catering Equipment Delivery<br>center → Catering Center<br>received_by → User<br>items → Catering Equipment Return Item<br>amended_from → Catering Equipment Return |
| [Catering Equipment Return Item](../taj_core/catering/doctype/catering_equipment_return_item/catering_equipment_return_item.json) | فرعي | equipment → Catering Equipment<br>serial_no → Catering Equipment Unit |
| [Catering Equipment Unit](../taj_core/catering/doctype/catering_equipment_unit/catering_equipment_unit.json) | رئيسي | equipment → Catering Equipment<br>current_center → Catering Center |
| [Catering Items](../taj_core/catering/doctype/catering_items/catering_items.json) | رئيسي | item_code → Item<br>uom → UOM |
| [Catering Location](../taj_core/catering/doctype/catering_location/catering_location.json) | رئيسي | — |
| [Catering Location Split](../taj_core/catering/doctype/catering_location_split/catering_location_split.json) | فرعي | service_period → Catering Service Period<br>meal_type → Catering Meal Type<br>location → Catering Location<br>client → Catering Client<br>buffet → Catering Buffet |
| [Catering Meal Package](../taj_core/catering/doctype/catering_meal_package/catering_meal_package.json) | رئيسي | meal_type → Catering Meal Type<br>default_section → Catering Menu Section<br>items → Catering Meal Package Item |
| [Catering Meal Package Item](../taj_core/catering/doctype/catering_meal_package_item/catering_meal_package_item.json) | فرعي | section → Catering Menu Section<br>dish → Catering Dish<br>uom → UOM<br>serving_uom → UOM<br>serving_for_uom → UOM |
| [Catering Meal Plan](../taj_core/catering/doctype/catering_meal_plan/catering_meal_plan.json) | رئيسي | meal_type → Catering Meal Type<br>menu_template → Catering Menu Template<br>items → Catering Meal Plan Item |
| [Catering Meal Plan Item](../taj_core/catering/doctype/catering_meal_plan_item/catering_meal_plan_item.json) | فرعي | dish → Catering Dish<br>dish_type → Catering Dish Type<br>supply_mode → Catering Dish Supply Mode<br>section → Catering Menu Section |
| [Catering Meal Type](../taj_core/catering/doctype/catering_meal_type/catering_meal_type.json) | رئيسي | — |
| [Catering Menu](../taj_core/catering/doctype/catering_menu/catering_menu.json) | رئيسي | amended_from → Catering Menu<br>uom → UOM<br>dish_lines → Catering Menu Dish Line<br>previous_menu → Catering Menu |
| [Catering Menu Assignment](../taj_core/catering/doctype/catering_menu_assignment/catering_menu_assignment.json) | رئيسي | catering_season → Catering Season<br>center → Catering Center<br>catering_menu → Catering Menu |
| [Catering Menu Dish Line](../taj_core/catering/doctype/catering_menu_dish_line/catering_menu_dish_line.json) | فرعي | service_period → Catering Service Period<br>meal_type → Catering Meal Type<br>service_location → Catering Location<br>section → Catering Menu Section<br>dish → Catering Dish<br>meal_package → Catering Meal Package<br>serving_uom → UOM<br>serving_for_uom → UOM<br>uom → UOM |
| [Catering Menu Line Role](../taj_core/catering/doctype/catering_menu_line_role/catering_menu_line_role.json) | رئيسي | default_row_type → Catering Menu Row Type |
| [Catering Menu Row Type](../taj_core/catering/doctype/catering_menu_row_type/catering_menu_row_type.json) | رئيسي | — |
| [Catering Menu Section](../taj_core/catering/doctype/catering_menu_section/catering_menu_section.json) | رئيسي | — |
| [Catering Menu Template](../taj_core/catering/doctype/catering_menu_template/catering_menu_template.json) | رئيسي | meal_type → Catering Meal Type<br>items → Catering Menu Template Item |
| [Catering Menu Template Item](../taj_core/catering/doctype/catering_menu_template_item/catering_menu_template_item.json) | فرعي | dish_type → Catering Dish Type<br>supply_mode → Catering Dish Supply Mode<br>dish → Catering Dish<br>default_section → Catering Menu Section |
| [Catering Operation](../taj_core/catering/doctype/catering_operation/catering_operation.json) | رئيسي | — |
| [Catering Preparation Method](../taj_core/catering/doctype/catering_preparation_method/catering_preparation_method.json) | رئيسي | default_section → Catering Menu Section<br>default_workstation → Catering Workstation<br>materials → Catering Preparation Method Material<br>default_dish_type → Catering Dish Type<br>default_uom → UOM |
| [Catering Preparation Method Material](../taj_core/catering/doctype/catering_preparation_method_material/catering_preparation_method_material.json) | فرعي | material_item → Item<br>uom → UOM<br>workstation → Catering Workstation<br>operation → Catering Operation |
| [Catering Production Distribution](../taj_core/catering/doctype/catering_production_distribution/catering_production_distribution.json) | فرعي | client → Catering Client<br>buffet → Catering Buffet<br>location → Catering Location |
| [Catering Production Plan](../taj_core/catering/doctype/catering_production_plan/catering_production_plan.json) | رئيسي | center → Catering Center<br>catering_menu → Catering Menu<br>service_period → Catering Service Period<br>meal_type → Catering Meal Type<br>dish_adjustments → Catering Dish Adjustment<br>items → Catering Production Plan Item<br>material_request → Material Request<br>season → Catering Season<br>distribution_details → Catering Production Distribution |
| [Catering Production Plan Item](../taj_core/catering/doctype/catering_production_plan_item/catering_production_plan_item.json) | فرعي | dish → Catering Dish<br>location → Catering Location<br>buffet → Catering Buffet<br>item_code → Item<br>demand_uom → UOM<br>production_uom → UOM<br>purchase_uom → UOM<br>issue_uom → UOM<br>rounding_difference_uom → UOM<br>batch_uom → UOM<br>workstation → Catering Workstation<br>output_uom → UOM<br>exact_uom → UOM<br>receiving_uom → UOM |
| [Catering Production Profile](../taj_core/catering/doctype/catering_production_profile/catering_production_profile.json) | رئيسي | dish → Catering Dish<br>driver_item → Item<br>workstation → Catering Workstation<br>driver_serving_uom → UOM<br>driver_serving_for_uom → UOM<br>driver_batch_uom → UOM<br>driver_pack_content_uom → UOM<br>output_uom → UOM<br>driver_purchase_uom → UOM<br>driver_purchase_content_uom → UOM<br>driver_issue_uom → UOM<br>driver_issue_content_uom → UOM<br>materials → Catering Production Profile Material |
| [Catering Production Profile Material](../taj_core/catering/doctype/catering_production_profile_material/catering_production_profile_material.json) | فرعي | material_item → Item<br>uom → UOM<br>purchase_uom → UOM<br>purchase_content_uom → UOM<br>issue_uom → UOM<br>issue_content_uom → UOM |
| [Catering Rate Decision](../taj_core/catering/doctype/catering_rate_decision/catering_rate_decision.json) | رئيسي | season → Catering Season<br>item → Item<br>dish → Catering Dish<br>uom → UOM<br>approved_by → User |
| [Catering Season](../taj_core/catering/doctype/catering_season/catering_season.json) | رئيسي | service_days → Catering Season Day |
| [Catering Season Day](../taj_core/catering/doctype/catering_season_day/catering_season_day.json) | فرعي | service_period → Catering Service Period |
| [Catering Season Evidence](../taj_core/catering/doctype/catering_season_evidence/catering_season_evidence.json) | رئيسي | season → Catering Season<br>item → Item<br>uom → UOM |
| [Catering Season Return](../taj_core/catering/doctype/catering_season_return/catering_season_return.json) | رئيسي | season → Catering Season<br>center → Catering Center<br>client → Catering Client<br>items → Catering Season Return Item<br>amended_from → Catering Season Return |
| [Catering Season Return Item](../taj_core/catering/doctype/catering_season_return_item/catering_season_return_item.json) | فرعي | item → Item<br>uom → UOM<br>stock_uom → UOM |
| [Catering Service Period](../taj_core/catering/doctype/catering_service_period/catering_service_period.json) | رئيسي | — |
| [Catering Workstation](../taj_core/catering/doctype/catering_workstation/catering_workstation.json) | رئيسي | capacity_uom → UOM |
