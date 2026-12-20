function [orders,ord1,ord2] = ind2ord(index,N)
% 转换order_index到order
% 
% % 1d 输入 order index，输出orders序列=[a1,a2,...]
% 输出 full order list: order1
%
% % 2d 输入 order index (矩阵线性索引)，输出orders序列=[a1,b1;a2,b2;...]
% 输出 full order list: [ord1,ord2]

if min(N)==1
    % 识别出1*N或N*1的1D情况
    N = max(N);
end
if numel(N)>1
    [ord2,ord1] = meshgrid(((0:N(2)-1)-floor(N(2)/2)), ((0:N(1)-1)-floor(N(1)/2)));
    orders(:,1) = ord1(index);
    orders(:,2) = ord2(index);
else
    ord1 = (0:N-1)-floor(N/2);
    orders = ord1(index); 
end
end