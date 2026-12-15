# النماذج المفتوحة ونتائج الاختبار الخارجي

## النماذج التي فُحصت محليًا

| النموذج | نوع الدليل | الناتج |
|---|---|---|
| Braced Frame 2D | مثال صناعي صغير من OpenAEC | 6 عقد، 10 أعضاء، ودعامتان. تعديل حمل اصطناعي لتجربة تقادم تقرير الجرد. |
| Steel Hall | نموذج تحليلي من OpenAEC لهنجر ستيل 36×24 م | 91 عقدة، 198 عضوًا، و14 نقطة تثبيت. تعديل حمل اصطناعي. الملف بصيغة IFCFEM الأصلية وهي JSON. |
| BIM4EEB Finland | IFC لمبنى قائم من مشروع BIM4EEB | 939 كيان IfcElement منها 335 فتحة و6 أعمدة. لا توجد مجموعات IfcElementQuantity. حُرّك عمود واحد في نسخة مشتقة للاختبار فقط. |
| Schependomlaan | ملفا تخطيط زمني منشوران للمشروع السكني نفسه | الأسبوعان 26 و27. 854 و1,025 عنصرًا، وصفر GlobalId مشترك. فحص الهندسة وجد 90 تطابقًا فريدًا للكمرات و5 للأعمدة، من مواقع رؤوس مجسماتها عند تقريب إحداثيات العالم إلى 1 مم. |

## نتيجة المقارنة

على 3 نماذج خارجية و12 حزمة، منها 9 أخطاء مدخلة عمدًا، كشف فحص قابلية القراءة 3، وفحص الجرد 6، وإضافة تتبع المصدر والإصدار 9. ثلاث ضوابط سليمة مرت بكل الطرق. الأرقام تخص هذه الحزم. اختبار Schependomlaan استخدم الملفين كما نشرهما المؤلف؛ وهما نسختا تخطيط زمني. اختلاف الجرد فيهما نتيجة معقولة لاختلاف المرحلة. تطابق رؤوس المجسم لا يثبت تطابق المادة أو الأحمال أو وظيفة العنصر.

- [جدول المقارنة الخارجي](transfer-pilot/comparison.csv)
- [الجرد والبصمات](transfer-pilot/inventory.json)
- [المقارنة بين الأسبوعين](schependomlaan-comparison.json)
- [بصمات وروابط تنزيل الأسبوعين](schependomlaan-sources.json)
- [سكربت اختبار النقل](external_transfer_test.py)
- [سكربت مقارنة الأسبوعين](compare_published_weeks.py)

## المصادر

- [OpenAEC Foundation، أمثلة Open FEM Studio Mechanics](https://github.com/OpenAEC-Foundation/open-fem-studio-mechanics/tree/064f4077c7447105938546de6ee952c110f801ee/examples). شروط ترخيص المشروع وتوزيع مكوّناته مذكورة في README الخاص به. الأمثلة خيالية، واستُخدمت مدخلاتها فقط.
- [BIM4EEB Project، Zenodo، CC BY 4.0](https://zenodo.org/records/6685810). تم مطابقة MD5 للملف الفنلندي مع القيمة المنشورة. نسخة R1 تحتوي تغيير موضع محلي اصطناعي.
- [Stijn van Schaijk وشركاء المشروع، Schependomlaan](https://github.com/openBIMstandards/Archive-DataSetSchependomlaan). حقوق الملكية الأصلية لأصحابها. [ملف الترخيص CC BY 4.0](https://raw.githubusercontent.com/openBIMstandards/Archive-DataSetSchependomlaan/master/LICENSE.MD). يحدد وصف المصدر الاستخدام العلمي والأكاديمي؛ المقارنة الحالية أجريت لهذا الغرض.

## نماذج إضافية مرشحة

- [IDEA StatiCa، Steel Warehouse](https://www.ideastatica.com/support-center/sample-projects/steel-warehouse). ملف SAP2000 للنظام العام وملفات الوصلات ورابط IFC. صفحة المورد لا تذكر ترخيصًا مفتوحًا لملفات المثال. يصلح كمرجع معاينة وفق شروطه.
- [RWTH Aachen، RestageIFC](https://zenodo.org/records/21470658). مشروع تجريبي منفّذ من خرسانة وخشب وستيل، مع بيانات تجميع وتوقيتات فعلية. CC BY 4.0. حجم الملف نحو 190 MB.
- [TUM، GNI BIM Dataset](https://zenodo.org/records/19722012). نماذج طلابية، منها 7 فرق نشرت معماري وإنشائي لنفس المبنى. CC BY 4.0. تصلح لاختبار اختلاف المخرجات بين التخصصات.
