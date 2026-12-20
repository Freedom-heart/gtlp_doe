function output = loss_func_phi(dose2phi,levels,target_phi)
% 输入：
% dose2phi: 基于物理模型的响应函数handle
% levels: 1D/2D的dose分布，取值0-255
% target_phi: 需要优化的目标相位
% 输出：
% 损失函数值 output

% use physical phase
phi = dose2phi(levels);
output = sum((target_phi-phi).^2,'all');
end