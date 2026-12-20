function [orders,index] = prop_orders(lambda,pitch,N)
% 计算可传播的模式
% 假设整个区域为一个重复周期
% 级次 orders
% 级次索引 index
if numel(N)==1 || min(N)==1
    % 1D
    N = max(N);
    orders = ind2ord(1:N,N);
    s = lambda./N/pitch .* orders;
    orders = orders(abs(s)<1);
    index = ord2ind(orders,N);
else
    % 2D
    orders = ind2ord(1:prod(N),N);
    s = lambda./N/pitch .* orders;
    orders = orders(s(:,1).^2+s(:,2).^2<1,:);
    index = ord2ind(orders,N);
end