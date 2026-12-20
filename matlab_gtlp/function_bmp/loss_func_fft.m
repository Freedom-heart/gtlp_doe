function output = loss_func_fft(dose2phi,levels,orders)
% 输入：
% dose2phi: 基于物理模型的响应函数handle
% levels: 1D/2D的dose分布，取值0-255
% orders: 需要优化的级次
%       1D情况，[a1,a2,...]
%       2D情况，[a1,b1;a2,b2;...]
% 输出：
% 损失函数值 output

% use physical phase
phi = dose2phi(levels);
N = size(phi);
order_index = ord2ind(orders,N);
% calc DE
I = diffraction_fft(dose2phi(levels));
% target DE
I_obj = zeros(N);
I_obj(order_index) = 1/length(order_index);
% error
output = sum((I-I_obj).^2,'all');
end