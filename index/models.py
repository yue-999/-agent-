# 导入用户模型
from .pojo.userModels import CustomUser

# 为了Django admin能够正确识别模型，我们需要在这里重新声明
__all__ = ['CustomUser']
