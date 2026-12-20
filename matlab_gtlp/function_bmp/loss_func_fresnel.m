function output = loss_func_fresnel(dose2phi,levels,focal_len)
% use physical phase
phi = dose2phi(levels);
M = length(phi);
order_index = ord2ind(orders,M);
% calc DE
I = calc_DE(dose2phi(levels));
% target DE
I_obj = zeros(1,M);
I_obj(order_index) = 1/length(orders);
% error
output = sum((I-I_obj).^2);
end