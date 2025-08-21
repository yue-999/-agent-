"""
合同风险分析知识库
基于实际案例和行业经验的风险规则库
"""

class ContractRiskRules:
    
    # 一、合同条款设计风险
    QUALITY_CLAUSE_RISKS = [
        {
            'name': '质量条款空心化',
            'risk_type': '质量条款风险',
            'level': 'high',
            'score': 35,
            'patterns': [
                r'符合.*国家标准',
                r'符合.*行业标准',
                r'质量.*标准.*未明确',
                r'验收.*标准.*模糊',
                r'技术.*指标.*未量化'
            ],
            'description': '质量条款表述模糊，缺乏量化指标，易导致争议',
            'case': '某烘焙企业因未明确面粉重金属内控标准（仅约定"符合国标"），供应商以符合国标抗辩，企业承担全部召回损失',
            'suggestions': [
                '量化指标：如"钢材屈服强度≥345MPa，盐雾测试≥96小时"',
                '绑定验收权：约定第三方检测程序及费用承担方',
                '明确技术参数和验收标准'
            ],
            'keywords': ['质量', '标准', '验收', '技术指标', '量化']
        }
    ]
    
    LIABILITY_RISKS = [
        {
            'name': '违约责任倒挂',
            'risk_type': '违约责任风险',
            'level': 'high',
            'score': 40,
            'patterns': [
                r'违约金.*比例.*失衡',
                r'赔偿.*比例.*不对等',
                r'责任.*承担.*不公平',
                r'违约.*赔偿.*差异.*大'
            ],
            'description': '上下游违约金比例失衡，导致追偿不足',
            'case': '手机代工厂因芯片断供赔偿主机厂1.2亿，向供应商仅追回37万，净亏1.16亿',
            'suggestions': [
                '责任防火墙：约定"对下游赔偿总额≤合同金额30%"',
                '链式追责：供应商需承担买方对第三方的实际损失+20%间接损失',
                '设置责任上限和追偿机制'
            ],
            'keywords': ['违约金', '赔偿', '责任', '追偿', '比例']
        }
    ]
    
    # 二、供应链中断与不可抗力风险
    FORCE_MAJEURE_RISKS = [
        {
            'name': '不可抗力范围过窄',
            'risk_type': '不可抗力风险',
            'level': 'high',
            'score': 30,
            'patterns': [
                r'不可抗力.*仅.*地震.*战争',
                r'不可抗力.*范围.*过窄',
                r'未约定.*制裁.*断供',
                r'未约定.*传染病.*疫情'
            ],
            'description': '不可抗力条款范围过窄，未覆盖新型风险',
            'case': '光伏企业因未约定"经济制裁"属不可抗力，断供后赔偿供应商20%违约金',
            'suggestions': [
                '动态清单：扩展至"重大传染病、国际制裁、数据安全审查"',
                '损失分摊：不可抗力持续30天后可重新议价或终止合同',
                '明确不可抗力的具体情形和处理方式'
            ],
            'keywords': ['不可抗力', '制裁', '断供', '疫情', '传染病']
        },
        {
            'name': '中断应急机制缺失',
            'risk_type': '供应链风险',
            'level': 'high',
            'score': 35,
            'patterns': [
                r'未约定.*应急.*机制',
                r'未约定.*备选.*方案',
                r'断供.*处理.*未明确',
                r'应急.*接管.*未约定'
            ],
            'description': '缺乏供应链中断的应急处理机制',
            'case': '一次断供30天可吞噬企业全年利润（如新能源车企日损800万）',
            'suggestions': [
                '双源供应：要求供应商签约后30天内提供备选生产方案',
                '应急接管权：断供超15天可接管生产线或委托第三方生产',
                '建立72小时应急响应机制'
            ],
            'keywords': ['应急', '断供', '备选', '接管', '机制']
        }
    ]
    
    # 三、知识产权与合规连带风险
    IP_RISKS = [
        {
            'name': '技术成果归属不明',
            'risk_type': '知识产权风险',
            'level': 'high',
            'score': 30,
            'patterns': [
                r'技术.*成果.*归属.*未明确',
                r'知识产权.*权属.*未约定',
                r'模具.*权属.*不明',
                r'技术.*保密.*未约定'
            ],
            'description': '技术成果归属不明确，易导致知识产权纠纷',
            'case': '医疗设备企业未约定模具权属，供应商转售技术致其损失40%市场份额',
            'suggestions': [
                '权属条款：明确"合作中产生的技术成果归采购方所有，保密期10年"',
                '设置技术保密条款和违约责任',
                '明确知识产权归属和使用范围'
            ],
            'keywords': ['技术', '知识产权', '权属', '保密', '模具']
        },
        {
            'name': '环保连带责任',
            'risk_type': '合规风险',
            'level': 'high',
            'score': 35,
            'patterns': [
                r'环保.*责任.*未明确',
                r'供应商.*合规.*未约定',
                r'二级.*供应商.*未审查',
                r'ESG.*要求.*未明确'
            ],
            'description': '供应商环保合规问题可能导致连带责任',
            'case': '化工企业因二级供应商违规排污，被连带罚款3200万元',
            'suggestions': [
                '穿透审查：要求供应商确保三级供应商合规，违规全额赔偿',
                'ESG绑定：合作前筛查供应商环境管理体系',
                '建立供应商合规审查机制'
            ],
            'keywords': ['环保', '合规', '供应商', 'ESG', '责任']
        }
    ]
    
    # 四、争议解决与执行效率风险
    DISPUTE_RISKS = [
        {
            'name': '管辖条款缺失',
            'risk_type': '争议解决风险',
            'level': 'medium',
            'score': 20,
            'patterns': [
                r'管辖.*条款.*缺失',
                r'争议.*解决.*未明确',
                r'法院.*管辖.*未约定',
                r'仲裁.*条款.*未明确'
            ],
            'description': '争议解决条款不明确，影响执行效率',
            'case': '异地诉讼平均耗时18个月（成本占争议额15%-20%），本地诉讼仅6个月',
            'suggestions': [
                '明确约定"争议由采购方所在地法院管辖，适用简易程序"',
                '设置仲裁条款和管辖法院',
                '约定争议解决方式和适用法律'
            ],
            'keywords': ['管辖', '争议', '法院', '仲裁', '解决']
        },
        {
            'name': '验收与证据链漏洞',
            'risk_type': '证据风险',
            'level': 'medium',
            'score': 25,
            'patterns': [
                r'验收.*程序.*未明确',
                r'封样.*留存.*未约定',
                r'证据.*链.*不完整',
                r'异议.*时效.*未明确'
            ],
            'description': '验收程序和证据保全机制不完善',
            'case': '87%质量纠纷因未封存样品败诉',
            'suggestions': [
                '封样留存：三方密封样品分存采购方、供应商及独立机构',
                '阶梯时效：到货7日内初检→15日内复检→30日内书面异议',
                '建立完整的验收和证据保全机制'
            ],
            'keywords': ['验收', '封样', '证据', '异议', '时效']
        }
    ]
    
    # 五、成本与支付失控风险
    PAYMENT_RISKS = [
        {
            'name': '预付款比例过高',
            'risk_type': '支付风险',
            'level': 'high',
            'score': 30,
            'patterns': [
                r'预付款.*超过.*30%',
                r'预付款.*比例.*过高',
                r'未约定.*银行.*保函',
                r'付款.*条件.*不合理'
            ],
            'description': '预付款比例过高，存在资金冻结风险',
            'case': '87%企业因预付款>30%遭遇资金冻结风险',
            'suggestions': [
                '阶梯付款：预付款≤20%（需银行保函）→进度款按生产节点支付→质保金15%留存2年',
                '要求供应商提供银行保函或担保',
                '设置合理的付款条件和比例'
            ],
            'keywords': ['预付款', '比例', '保函', '付款', '资金']
        },
        {
            'name': '价格波动无对冲',
            'risk_type': '价格风险',
            'level': 'medium',
            'score': 20,
            'patterns': [
                r'价格.*波动.*未约定',
                r'调价.*机制.*缺失',
                r'成本.*控制.*未明确',
                r'市场.*价格.*未考虑'
            ],
            'description': '缺乏价格波动应对机制',
            'case': '2022年大宗商品价格波动达十年峰值',
            'suggestions': [
                '引入期货工具锁定成本，或约定"价格波动超10%时双方按比例分担"',
                '设置价格调整机制和上限',
                '建立成本控制和对冲机制'
            ],
            'keywords': ['价格', '波动', '调价', '成本', '市场']
        }
    ]
    
    @staticmethod
    def get_all_rules():
        """获取所有风险规则"""
        all_rules = []
        all_rules.extend(ContractRiskRules.QUALITY_CLAUSE_RISKS)
        all_rules.extend(ContractRiskRules.LIABILITY_RISKS)
        all_rules.extend(ContractRiskRules.FORCE_MAJEURE_RISKS)
        all_rules.extend(ContractRiskRules.IP_RISKS)
        all_rules.extend(ContractRiskRules.DISPUTE_RISKS)
        all_rules.extend(ContractRiskRules.PAYMENT_RISKS)
        return all_rules
    
    @staticmethod
    def get_rules_by_category(category):
        """根据风险类别获取规则"""
        category_map = {
            'quality': ContractRiskRules.QUALITY_CLAUSE_RISKS,
            'liability': ContractRiskRules.LIABILITY_RISKS,
            'force_majeure': ContractRiskRules.FORCE_MAJEURE_RISKS,
            'ip': ContractRiskRules.IP_RISKS,
            'dispute': ContractRiskRules.DISPUTE_RISKS,
            'payment': ContractRiskRules.PAYMENT_RISKS
        }
        return category_map.get(category, [])
    
    @staticmethod
    def get_risk_categories():
        """获取风险类别列表"""
        return [
            {'id': 'quality', 'name': '合同条款设计风险', 'description': '质量条款、违约责任等设计风险'},
            {'id': 'liability', 'name': '违约责任风险', 'description': '违约责任倒挂、追偿不足等风险'},
            {'id': 'force_majeure', 'name': '供应链中断风险', 'description': '不可抗力、应急机制等风险'},
            {'id': 'ip', 'name': '知识产权风险', 'description': '技术成果归属、环保合规等风险'},
            {'id': 'dispute', 'name': '争议解决风险', 'description': '管辖条款、证据链等风险'},
            {'id': 'payment', 'name': '支付风险', 'description': '预付款、价格波动等风险'}
        ]
