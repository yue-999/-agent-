from django.db import models
from django.utils import timezone
import uuid


class ProductPriceHistory(models.Model):
    """商品价格历史表"""
    id = models.IntegerField(verbose_name="商品ID", primary_key=True)
    product_name = models.CharField(max_length=100, verbose_name="商品名称")
    low_price = models.CharField(max_length=100, verbose_name="最低价")
    high_price = models.CharField(max_length=100, verbose_name="最高价")
    avg_price = models.CharField(max_length=100, verbose_name="平均价")
    change = models.DecimalField(max_digits=100, decimal_places=2, verbose_name="价格变化")
    date_time = models.CharField(max_length=100, verbose_name="日期时间")
    tips = models.CharField(max_length=255, verbose_name="备注", null=True, blank=True)
    crawl_time = models.DateTimeField(verbose_name="爬取时间", default=timezone.now)

    class Meta:
        verbose_name = "商品价格历史"
        verbose_name_plural = verbose_name
        db_table = "product_prices_history"
        ordering = ['id', 'crawl_time']

    def __str__(self):
        return f"{self.product_name} - {self.date_time}"
